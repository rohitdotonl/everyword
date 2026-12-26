"""The panel's helper. The panel sends one line for each request and gets one line back.

It looks words up directly and saves them straight into the shared file, so the panel
works, and nothing is lost, while the phone page is off.
"""
from datetime import date
import json
import os
from pathlib import Path
import selectors
import shutil
import sqlite3
import subprocess
import sys
import time

from learning import store, watch
from lexcore import LexCore, normalized
from lexcore.audio import play_recording, speak

from .daily import daily_entry
from .idle import IdlePolicy

HISTORY = "panel_history"  # The setting behind "Turn off history". It covers this panel, not the phone.
STORE_ERRORS = (sqlite3.Error, OSError, RuntimeError)


def selected_text(text):
    key = normalized(text)
    return text.strip() if key and text.strip().lower() == key else key


def selection():
    try:
        with subprocess.Popen(
            ["wl-paste", "--primary", "--no-newline", "--type", "text"],
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
        ) as child:
            value = b""
            deadline = time.monotonic() + 0.8
            try:
                with selectors.DefaultSelector() as ready:
                    ready.register(child.stdout, selectors.EVENT_READ)
                    while len(value) <= 512 and ready.select(
                        max(0, deadline - time.monotonic())
                    ):
                        chunk = os.read(child.stdout.fileno(), 513 - len(value))
                        if not chunk:
                            return selected_text(value.decode("utf-8", "strict"))
                        value += chunk
            finally:
                if child.poll() is None:
                    child.kill()
        return ""
    except (FileNotFoundError, UnicodeDecodeError):
        return ""


def capture_selection():
    result = {}
    if os.environ.get("EVERYWORD_SELECTION_CONTEXT", "1") != "0":
        try:
            probe = subprocess.run(
                [sys.executable, "-I", str(Path(__file__).with_name("selection_context.py"))],
                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                timeout=0.65, check=True,
            )
            result = json.loads(probe.stdout)
        except (OSError, subprocess.SubprocessError, ValueError):
            pass
    if result.get("blocked"):
        return {"selection": ""}
    word = selection()
    captured = result.get("selection", "")
    # Never attach evidence to a stale or differently selected word.
    if captured and captured == word and result.get("context"):
        return result
    return {"selection": word}


def contents(db):
    """Everything the Library shows."""
    saved = store.bookmarks(db)
    return {"historyEnabled": bool(store.setting(db, HISTORY, 1)), "history": store.recent(db, -1),
            "saved": [word for word, _ in saved], "savedReadings": {word: sense for word, sense in saved if sense}}


def record(db, result, typed, context):
    """Save one lookup, and the meaning its sentence pointed to. The sentence itself is not kept."""
    store.record(db, result["key"], normalized(typed), source="laptop")
    sense = result["groups"][0]["senses"][0] if context else {}
    # "Past tense of break" would make a poor flashcard, so leave those to the main meaning.
    if sense.get("id") and not (sense.get("baseWord") or sense.get("inflection")):
        store.note_reading(db, result["key"], sense["id"])


def context_limited(engine):
    """Report installed sentence features that could not help with this lookup."""
    features = engine.status()["features"]
    return (any(features.get(name) in ("failed", "retrying", "missing runtime") for name in ("senses", "fallback"))
            or any(features.get(name) == "stale" for name in ("vectors", "grammar", "syntax", "register")))


def dispatch(engine, action, argument="", context="", span=None, *, on_preview=None):
    if action == "selection":
        return capture_selection()
    if action == "suggest":
        if isinstance(argument, str) and argument.lstrip().startswith("?"):
            description = argument.lstrip()[1:].strip()
            if not description:
                return {"suggestions": [], "hint": "describeWord"}
            if len(description) > 512:
                return {"suggestions": [], "hint": "descriptionLong"}
            reply = engine.reverse(description)
            hits = reply["results"]
            return {"suggestions": [hit["word"] for hit in hits],
                    "parts": {hit["word"]: [hit["pos"]] for hit in hits},
                    "definitions": {hit["word"]: hit["definition"] for hit in hits},
                    "hint": "noConcept" if reply["available"] else "indexMissing"}
        return engine.suggest(argument)
    key = normalized(argument)
    if action == "study":
        return engine.study(argument, sense_id=context)
    if action == "recent":
        daily = daily_entry(engine, date.today())
        with store.connect() as db:
            enabled = bool(store.setting(db, HISTORY, 1))
            history = store.recent(db, 3) if enabled else []
            if daily:
                daily["saved"] = store.bookmarked(db, daily["key"])
        return {
            "daily": daily,
            "history": history,
            "historyEnabled": enabled,
            "parts": {word: engine.analyze(word)["parts"][:3] for word in history},
            "trouble": watch.trouble(),
        }
    if action in ("enableHistory", "disableHistory", "clearHistory"):
        with store.connect() as db:
            if action == "clearHistory":
                store.forget(db)
            else:
                store.change_setting(db, HISTORY, action == "enableHistory")
            return contents(db)
    if action == "library":
        with store.connect() as db:
            return contents(db)
    if not key:
        return {"invalid": True}
    if action in ("forget", "save", "remove"):
        reading = ()
        if action == "save" and context:
            # Save only the canonical display spelling and a verified sense ID.
            entry = engine.lookup(argument, exact=True, fields=["id"], example_limit=0)
            group = next((g for g in entry.get("groups", []) if any(
                s["id"] == context for s in g["senses"])), None)
            if not group or entry["key"] != key:
                raise ValueError("Unknown bookmark meaning")
            reading = (context, group.get("spelling", key))
        with store.connect() as db:
            if action == "forget":
                store.forget(db, key)
                return {"key": key}
            if action == "save":
                store.bookmark(db, key, *reading)
            else:
                store.remove_bookmark(db, key)
        return {"key": key, "saved": action == "save"}
    if action not in ("lookup", "revisit"):
        return {"invalid": True}

    options = dict(context=context, span=span, example_limit=3)
    if on_preview and context:
        result = engine.lookup_progressively(argument, on_preview=on_preview, **options)
    else:
        result = engine.lookup(argument, **options)
    if any(g.get("spelling") for g in result.get("groups", [])):
        result["typedQuery"] = selected_text(argument)
    if result.get("key"):
        result["exampleForms"] = engine.example_forms(result)
    if context and result.get("groups") and context_limited(engine):
        result["contextLimited"] = True
    result["audio"] = bool(shutil.which("mpv"))
    try:
        with store.connect() as db:
            result["historyEnabled"] = bool(store.setting(db, HISTORY, 1))
            if action == "lookup" and result["historyEnabled"] and result.get("key") and result.get("groups"):
                record(db, result, argument, context)
            result["saved"] = store.bookmarked(db, result.get("key"))
    except STORE_ERRORS as error:
        # The meaning matters most. Show it, and say that the word was not saved.
        print(f"Everyword could not open your words: {error}", file=sys.stderr)
        result.pop("historyEnabled", None)
        result["notSaved"] = True
    return result


def handle_request(engine, policy, line):
    def preview(definition):
        print(json.dumps({"preview": definition}), flush=True)

    job = json.loads(line)
    if not isinstance(job, dict) or not isinstance(job.get("action"), str):
        raise ValueError("Expected an action")
    context = job.get("context", "")
    uses_models = context and job["action"] in ("lookup", "revisit")
    try:
        return dispatch(
            engine, job["action"], job.get("value", ""), context, job.get("span"),
            on_preview=preview if uses_models and job.get("progressive") is True else None,
        )
    finally:
        if uses_models:
            policy.used()


def serve(engine):
    policy = IdlePolicy(engine)
    for line in policy.lines(sys.stdin.buffer):
        try:
            result = handle_request(engine, policy, line)
        except (ValueError, TypeError, KeyError, *STORE_ERRORS):
            result = {"error": True}
        print(json.dumps(result), flush=True)
        del line, result


def practise():
    """Print the address of the Practise screen. On the laptop, start the phone page first if it is off."""
    from web import link, server
    if cloud := link.Cloud.saved():
        try:
            print(cloud.sign_in(practise=True))
        except link.Unreachable as error:
            print(error, file=sys.stderr)
            return 1
        return 0
    if not server.ensure_running():
        return 1
    print(f"{server.address()}#practise")
    return 0


def main(args):
    if not args:
        return 2
    if args == ["practise"]:
        return practise()
    if args[0] == "play":
        if len(args) != 2:
            return 2
        return int(not play_recording(args[1]))
    if args[0] == "speak":
        if len(args) not in (3, 4) or not normalized(args[1]) or args[2] not in ("UK", "US"):
            return 2
        return int(not speak(*args[1:]))
    with LexCore() as engine:
        if args == ["serve"]:
            serve(engine)
        else:
            print(json.dumps(dispatch(engine, *args)))
    return 0
