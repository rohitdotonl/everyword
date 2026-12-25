# Working on Everyword

One person uses this. Ease of use and low upkeep come before features. Read [everyword-handoff.md](everyword-handoff.md) first, including the list of rejected ideas.

- `dictionary/` is copied from LexCore commit 71bea7d. It knows nothing about the user's words. `engine/` is unchanged. Of the builders, only those for the basic dictionary are here. The sentence models are used when they are already in the dictionary folder. To add them on a new laptop, run LexCore's own installer with `--senses`. It uses the same folder.
- `learning/` holds the saved words, backups, the Lemma copy, and the choice of main meaning and advice (`words.py`).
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

Tests use a temporary home folder and an 80-word dictionary. GitHub also checks the advice and meanings against the full dictionary (`tests/test_real_words.py`), which runs locally too when the dictionary is installed.

```sh
python3 -m unittest discover -s tests
node --test tests/*.js
```

GitHub also builds the cloud image, limits it to Render's smallest computer, and moves into it with the full dictionary (`tests/try_cloud.py`).

The panel can run without a desktop: `sway` with `WLR_BACKENDS=headless`, and `quickshell -p` on the `shell` folder of github.com/basecamp/omarchy. Nix has both. Use a temporary home, because the panel saves words.
