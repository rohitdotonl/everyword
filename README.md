# Everyword

Look up a word on your phone or laptop while you read. Everyword shows the main meaning, says if the word is worth learning, and remembers every word you looked up.

It runs on your laptop, so the laptop must be awake and on the same Wi-Fi as your phone. The full plan is in [everyword-handoff.md](everyword-handoff.md). Steps 1 to 3 of it are here: phone lookup, Practise and the Omarchy panel. Kindle import comes in V2.

## Install

Run this on the laptop:

```sh
gh repo clone rohitdotonl/everyword ~/everyword && ~/everyword/install.sh
```

It uses the dictionary Lemma already installed. Without one, it downloads and builds it, which takes about 10 minutes. It may ask for your password once, to let your phone through the laptop's firewall (the part that blocks other devices). From then on Everyword starts by itself.

## Open it on your phone

1. The installer ends with a square code. Scan it with the phone's camera and open the link in Firefox.
2. In Firefox, open the ⋮ menu and choose **Add to Home screen**.

To see the code again, run `everyword link`. The link contains a private key, so do not share it.

## Use it

- Type a word, or say it with the microphone on your phone's keyboard. The meaning appears by itself.
- The word is saved once it has been on screen for 2 seconds, or when you leave the page.
- **Worth learning** means it will be offered when you practise. **Just look it up** means it is rare, old-fashioned or specialist. Tap that note to learn it anyway. It also changes by itself the third time you look the word up.
- The round button plays a recording if there is one, and otherwise uses your phone's own voice. Recordings need the internet. Everything else works without it.

The words you looked up lately are listed under the search box. A green sprout means you are learning the word, and a star means you own it.

## Practise

Tap **Practise** when you have a few minutes. It stops by itself after 10, or whenever you close it. Every answer is saved as you tap it. If the laptop is out of reach, the phone keeps the answer and sends it later.

- Reviews come first, then up to 5 new words a day: **Learn** or **Skip**. A skipped word returns if you look it up three more times.
- In a review, try to remember, tap **Show answer**, then **Got it** or **Not yet**. Everyword picks the next day to ask.
- The yellow bar at the top shows how much of the 10 minutes has gone.
- On the laptop, Space shows the answer, then the left arrow means **Not yet** and the right arrow **Got it**.
- If the meaning is not the one you met, open **Wrong meaning?** and tap the right one.
- Days you miss add nothing. A day ends at 4 in the morning.
- After about 90 days a word is tested in a sentence you have not seen in practice. Understand it there and you own it. If the dictionary has no spare sentence, you see the word alone.

## The panel on your laptop

The installer puts the **E** icon on the Omarchy bar. The panel works like Lemma, with the same keys, and shares its words with your phone. It works even when the phone page is off.

To look up a selected word with a shortcut, add these lines to `~/.config/hypr/bindings.lua` and choose keys you do not use yet. To move your Lemma shortcuts over instead, change `lexcore.lemma` to `everyword.panel` in them.

```lua
o.bind("SUPER + CTRL + J", "Everyword", { panel = "everyword.panel" })
o.bind("SUPER + CTRL + SHIFT + J", "Look up selected word", "omarchy-shell everyword.panel selection")
```

| In the panel | What it does |
| --- | --- |
| `bank \| We sat on the river bank.` | Finds the meaning that fits the sentence |
| `? fear of heights` | Finds a word from its description |
| Alt+Up, Alt+Down | Previous or next meaning |
| Alt+Left, Alt+Right | Back or forward |
| Ctrl+D | Bookmark this meaning. Bookmarks come first in Practise |
| Ctrl+C | Copy the meaning |
| Ctrl+U, Ctrl+Shift+U | British or American voice, when you are not typing in the search box |
| Double-click a word | Look it up |

- **Practise**, in the Library, opens the Practise screen in your browser. It replaces Lemma's short practice rounds.
- **Turn off history** covers the panel only. Removing a word, or clearing the history, also removes it from your phone. Bookmarks and words you are learning stay.
- When a sentence picks the meaning, the word's flashcard uses that meaning. The sentence is not kept.
- The panel never reads a selection in a password box, a terminal or a text box, when the app says what it is. To read only the selected word and never its sentence, set `EVERYWORD_SELECTION_CONTEXT=0`.

## Commands on the laptop

| Command | What it does |
| --- | --- |
| `everyword link` | Shows the code for your phone |
| `everyword status` | Checks that it is running, and counts words and backups |
| `everyword update` | Gets the newest version. You never have to |
| `everyword restore` | Puts back the newest backup. Add a date, such as `2027-01-31`, for an older one |

## Your words and backups

Your words are in `~/.local/share/everyword`, outside this repository. A backup is made every day the laptop is on, in the `backups` folder there. The last 30 are kept, and then one a month for two years. They are on the same laptop, so they protect against mistakes and damaged files, not against losing the laptop.

Words and bookmarks from Lemma are copied in when Everyword starts, and every hour after that. Lemma itself is not changed, and both panels can be on the bar. A word you remove in Everyword does not come back from Lemma unless you look it up there again.

## If the phone cannot connect

1. Check that the laptop is awake and both are on the same Wi-Fi. Guest Wi-Fi often stops devices from seeing each other.
2. Run `everyword link` and try the second address it prints.
3. Run `~/everyword/install.sh` again. It repairs the usual problems.
