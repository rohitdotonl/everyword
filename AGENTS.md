# Working on Everyword

One person uses this. Ease of use and low upkeep come before features. Read [everyword-handoff.md](everyword-handoff.md) first, including the list of rejected ideas.

- `dictionary/` is copied from LexCore commit 71bea7d. It knows nothing about the user's words. `engine/` is unchanged. Of the builders, only those for the basic dictionary are here. The ones for the sentence models are still in LexCore, and are needed when the Omarchy panel moves in.
- `learning/` holds the saved words, backups, the Lemma copy, and the choice of main meaning and advice (`words.py`).
- `learning/practice.py` holds the Practise rules: the next card, and what an answer changes. It keeps no session, so closing the page is always safe. `learning/fsrs/` is the review timing, copied in.
- `web/` holds the server and the page. `qrcodegen.py` is Project Nayuki's library, unchanged. `literata.woff2` is the Literata font (SIL Open Font License 1.1). Icons are Lucide (ISC), copied into the top of the page.
- In the page, yellow marks the word being read, like a highlighter pen, and the time bar. Green means learning, remembered or owned. Buttons are ink or grey.
- `everyword.py` is the laptop command and installer. Only the Python standard library is used.
- Never change the LexCore or Lemma repositories, the installed dictionary data or Lemma's own files.
- Never lose saved words. Change the tables by raising `VERSION` in `learning/store.py` and adding to `STEPS`. Never edit an old step.
- The page runs on plain http, so browser features that need https, such as `crypto.randomUUID`, are missing.
- LexCore objects must stay on the thread that made them.

Tests use a temporary home folder and an 80-word dictionary. GitHub also checks the advice and meanings against the full dictionary (`tests/test_real_words.py`), which runs locally too when the dictionary is installed.

```sh
python3 -m unittest discover -s tests
```
