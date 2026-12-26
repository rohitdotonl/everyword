# Working on Everyword

One person uses this. Ease of use and low upkeep come before features. Read [everyword-handoff.md](everyword-handoff.md) first, including the list of rejected ideas and the next action. [MANUAL.md](MANUAL.md) says what runs where, and how to repair it. Keep it true when you change a command, the hosting or the cost.

- `dictionary/` is copied from LexCore commit 71bea7d. It knows nothing about the user's words. `engine/` is unchanged. Of the builders, only those for the basic dictionary are here. The sentence models are used when they are already in the dictionary folder. To add them on a new laptop, run LexCore's own installer with `--senses`. It uses the same folder.
- `learning/` holds the saved words, backups, the Lemma copy, and the choice of main meaning and advice (`words.py`).
- `learning/offsite.py` sends the weekly copy to the private repository `everyword-words`, from the laptop only. It refuses a repository that is not private. `learning/watch.py` decides when the panel says that something has stopped. A new job that must not fail silently belongs in its `expected()`.
- `learning/practice.py` holds the Practise rules: the next card, and what an answer changes. It keeps no session, so closing the page is always safe. `learning/fsrs/` is the review timing, copied in.
- `web/` holds the server and the page. `qrcodegen.py` is Project Nayuki's library, unchanged. `literata.woff2` is the Literata font (SIL Open Font License 1.1). Icons are Lucide (ISC), copied into the top of the page.
- In the page, yellow marks the word being read, like a highlighter pen, and the time bar. Green means learning, remembered or owned. Buttons are ink or grey.
- `web/cloud.py` is the same page in the cloud, behind a sign-in, plus `/sync/` for the laptop, which uses the key. `web/link.py` is the laptop's side. `learning/sync.py` joins the two files.
- With the cloud in use, its file is the main one and the laptop's service only syncs. The laptop has a full copy, and its own changes wait in the `changes` table. A new function that the panel uses to change words needs `@store.shared`, or the change is lost at the next sync. Practise writes only in the cloud.
- The dictionary is not in the cloud image. The laptop sends it once, to the disk. If the page needs another dictionary file, add it to `DICTIONARY` in `web/cloud.py`.
- `render.yaml` is the setup on Render. Do not change the plan or the disk without asking: that changes what Rohit pays.
- `omarchy/` is copied from Lemma commit caef021. `plugin/` is what Omarchy loads. The installer copies it to `~/.config/omarchy/plugins/everyword.panel`, so edit it here and never there. `client.py` runs from this repository as `everyword panel serve`, one JSON line for each request.
- The panel writes straight to the shared file through `learning/store.py`. That is why it needs no queue while the server is off. Only a finished lookup is saved, never suggestions, previews or going back.
- Keep the panel's printed look and grey controls. Everything Lemma did must keep working. Practise is the one part that moved, to the web page.
- `everyword.py` is the laptop command and installer. Only the Python standard library is used.
- Never change the LexCore or Lemma repositories, the installed dictionary data or Lemma's own files.
- Never lose saved words. Change the tables by raising `VERSION` in `learning/store.py` and adding to `STEPS`. Never edit an old step.
- On the laptop the page runs on plain http, so browser features that need https, such as `crypto.randomUUID`, are missing.
- LexCore objects must stay on the thread that made them.

## Working with Rohit

- Rohit decides when to merge. A merge to `main` that touches the paths in `render.yaml` goes live on Render by itself once the tests pass, and the page is off for a few seconds. The laptop changes only when Rohit runs `everyword update`.
- The words, the key and the laptop cannot be reached from a cloud session. Ask Rohit to run `everyword status` and paste the result. Never ask for the key, and never put it or any of Rohit's words in the repository.
- The Render workspace also has another app. Do not touch it.

## Known limits

- **The dictionary may no longer build from its sources.** `dictionary/builders/sources.json` points to public files that change, and the checksums accept only the versions from December 2026. Kaikki plans to remove `english.gz`. So `dictionary/prepare.py` first downloads a finished copy from the private release named in `COPY`, and builds only if that fails. The `keep` job in GitHub makes that release when it is missing.
- If you change the builders, raise the number in `COPY`. Otherwise laptops and tests go on using the old copy. This needs a working build, so sources that are gone must be replaced first.
- A higher `VERSION` in the cloud pauses fetching on the laptop until `everyword update`. After three days of use the panel says so.
- If the phone loses its connection in the two seconds between a meaning appearing and being saved, and the page is then closed, that one lookup is not saved.
- A few technical words, such as *femur*, still say "Worth learning", because the dictionary has almost no "specialist" labels.
- The sentence models run from `_lexcore_ettin` in the folder of one Python version. A new Python version on the laptop turns them off until LexCore's installer runs again.
- Sending a different dictionary needs room for the old and new copies together on the 1 GB disk. One copy was about 400 MB in the tests. If it does not fit, the cloud keeps the old one, and 100 MB always stays free for the words.
- Some words have no spare sentence for the 90-day test, so they are shown alone: 19 of 52 checked.
- Not yet confirmed on Rohit's devices: the sound buttons, and choosing a meaning from a sentence with the models.

## Tests

Tests use a temporary home folder and an 80-word dictionary. GitHub also checks the advice and meanings against the full dictionary (`tests/test_real_words.py`), which runs locally too when the dictionary is installed.

```sh
python3 -m unittest discover -s tests
node --test tests/*.js
```

GitHub also builds the cloud image, limits it to Render's smallest computer, and moves into it with the full dictionary (`tests/try_cloud.py`).

The panel can run without a desktop: `sway` with `WLR_BACKENDS=headless`, and `quickshell -p` on the `shell` folder of github.com/basecamp/omarchy. Nix has both. Use a temporary home, because the panel saves words.
