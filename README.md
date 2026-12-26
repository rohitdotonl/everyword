# Everyword

Look up a word on your phone or laptop while you read. Everyword shows the main meaning, says if the word is worth learning, and remembers every word you looked up.

**Forgot how something works, or something broke? Open the [running manual](MANUAL.md).** It has the address, the key's place, repairs and costs.

It starts on your laptop, where the laptop must be awake and on the same Wi-Fi as your phone. After you move it to the cloud (a computer that is always on, which you rent), your phone works anywhere. The full plan is in [everyword-handoff.md](everyword-handoff.md). Steps 1 to 4 of it are here: phone lookup, Practise, the Omarchy panel and the cloud. Kindle import comes in V2.

## Install

Run this on the laptop:

```sh
gh repo clone rohitdotonl/everyword ~/everyword && ~/everyword/install.sh
```

It uses the dictionary Lemma already installed. Without one, it downloads a finished copy from this repository, about 300 MB. If that fails, it builds one, which takes about 10 minutes. It may ask for your password once, to let your phone through the laptop's firewall (the part that blocks other devices). From then on Everyword starts by itself.

## Move to the cloud

This uses [Render](https://render.com), a service that runs programs for you. It costs about $7.25 a month (December 2026). Your laptop keeps working as before until the last step has checked everything.

1. Open [this setup page](https://render.com/deploy?repo=https://github.com/rohitdotonl/everyword), let Render see the `everyword` repository, and press **Deploy Blueprint**. This starts the cost.
2. When it is live, open **everyword** in Render. Copy its address, which ends in `.onrender.com`. Under **Environment**, copy the value of `EVERYWORD_KEY`. Treat it like a password.
3. On the laptop, run the two lines below and paste the key when asked. The first time takes a few minutes, because the laptop sends the dictionary.

```sh
everyword update
everyword cloud https://YOUR-ADDRESS.onrender.com
```

4. Scan the code it shows with your phone. The phone then stays signed in.

What changes:

- The panel still works without the internet. What you look up there is sent when the laptop is online again. Practise needs the internet.
- A word from the phone appears in the panel within about a minute, and the other way round within seconds.
- To sign in another phone or browser, run `everyword link`. Each code works once, for 10 minutes.
- **If you lose your phone:** in Render, change `EVERYWORD_KEY` to a new password of at least 32 characters, then run `everyword cloud ADDRESS` again with the new key. That signs every phone out.
- **On a new laptop:** install Everyword, then run `everyword cloud ADDRESS`. Your words come back from the cloud.
- **To go back to the laptop only:** run `everyword cloud --off`, then `everyword link`. To stop paying, follow [these steps](MANUAL.md#what-it-costs-and-how-to-stop) in order, because deleting the service alone may not be enough.
- Render updates itself after a change reaches `main` and the tests pass.

## Open it on your phone

These steps are for the laptop alone, without the cloud.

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
| `everyword cloud ADDRESS` | Moves to the cloud, or repairs the connection |
| `everyword status` | Checks that it is running, and counts words and backups |
| `everyword update` | Gets the newest version. You never have to |
| `everyword restore` | Puts back the newest backup. Add a date, such as `2027-01-31`, for an older one, or `--github` for the newest weekly copy |

## Your words and backups

Your words are in `~/.local/share/everyword`, outside this repository. A backup is made every day the laptop is on, in the `backups` folder there. The last 30 are kept, and then one a month for two years. Without the cloud they are all on the same laptop, so they protect against mistakes and damaged files, not against losing the laptop.

With the cloud, your words are in both places, each with its own daily backups. Render also copies its whole disk every day and keeps 7 days. Once a week the laptop also sends a copy to your private GitHub repository `everyword-words`. If the cloud ever loses words, the laptop notices, keeps its own, and says so in `everyword status`.

Words and bookmarks from Lemma are copied in when Everyword starts, and every hour after that. Lemma itself is not changed, and both panels can be on the bar. A word you remove in Everyword does not come back from Lemma unless you look it up there again.

## If the phone cannot connect

In the cloud, check the phone's internet, then run `everyword status` on the laptop. Without the cloud:

1. Check that the laptop is awake and both are on the same Wi-Fi. Guest Wi-Fi often stops devices from seeing each other.
2. Run `everyword link` and try the second address it prints.
3. Run `~/everyword/install.sh` again. It repairs the usual problems.
