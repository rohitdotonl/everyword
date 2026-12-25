# Everyword: project handoff

Read this first. It carries over a long planning chat. **Steps 1 to 4 are built and in use: phone lookup, Practise, the Omarchy panel and the cloud. Kindle import has moved to V2.** The next action is at the end of Part 1.

# Part 1. Context and decisions

## The person and the goal
- Rohit speaks Haryanvi, Punjabi, Hindi and English, in that order. English is good enough that no translation is needed.
- The long-term hope is to write and speak English proficiently. **The software's job is only to grow vocabulary.**
- Reads physical books (looking words up on the phone), a Kindle, and the web on laptop and phone. Fiction and non-fiction. Writes personal blog posts and explainers.
- Will practise about 10 minutes a day.
- The software is for Rohit alone. Ease of use and low upkeep come first. A public release may come much later.

## How to work with Rohit
- Use plain, short language. Explain a technical term the first time it appears.
- Prefer pictures to long text.
- Give a recommendation, not a list of options. Rohit wants ideas and honest disagreement.
- Biggest fear: spending more time managing the software than learning words.

## Devices
- Laptop with Omarchy Linux, using Brave and Firefox. Android phone, using Firefox.
- Kindle basic, 10th generation, firmware 5.18.1.1.1, normally in airplane mode. Books are Rohit's own files, not bought from Amazon.
- The cloud runs on Render, in Singapore, paid from Rohit's Render credits: about $7.25 a month in December 2026. When the credits end, the card pays. Fly.io was the cheaper choice then, about $3 a month and inside its free plan. Moving there needs only its own setup file: the Dockerfile and `everyword cloud` work anywhere.

## Settled
- Name: **Everyword**. One private repository, `everyword`, containing everything.
- LexCore and Lemma code is copied in. Their public repositories stay untouched as safe copies.
- Lookup history is separate from flashcards. Words move across only when the app is opened.
- A lookup needs no tapping or choosing. The main meaning is picked when a word becomes a flashcard.
- Practice ends at 10 minutes or when the app is closed.
- Privacy is not a reason to reject an AI provider.

## Rejected, do not suggest again
Underlining words on web pages. Book preview. Examples from own books. Recording the book or sentence. Camera lookup. Feedback on writing. The Kindle phone app. An evening routine. The name Kosh, or other Hindi names.

## Useful findings
- **LexCore** (github.com/rohitdotonl/lexcore): Python, offline, about 1.66 GB with its models. Provides `suggest`, `lookup`, `study`, `reverse` and audio, plus word frequency and usage labels. `lookup` accepts a sentence to choose the meaning. The right meaning came first in 761 of 1,000 tests and in the top three in 958.
- LexCore's data is worth keeping. Its weak spots are simple explanations (hand-prepared for about 3,100 meanings) and examples.
- **Frequency alone is a poor guide to usefulness.** LexCore calls anything under once per million words "rare", which wrongly includes *wistful*, *sullen*, *lurch* and *ephemeral*. *Brusque* (keep) and *quire* (don't) are almost equally rare. Combine a lower cut-off with labels such as archaic and specialist.
- **Lemma** (github.com/rohitdotonl/lemma): the Omarchy panel. Its library is SQLite at `~/.local/share/omarchy-dictionary/library.sqlite3`. History keeps one time per word, with no count or meaning. Bookmarks keep a meaning ID.
- **Kindle:** lookups are in `system/vocabulary/vocab.db`, table `LOOKUPS`, including the sentence. It should mount as a USB drive. Not yet tested on this device.
- **Review timing:** the `fsrs` Python package (6.3.4, MIT) schedules each review for when a word is about to be forgotten.
- **Free AI (after the trial):** OpenRouter first, with 50 free requests a day or 1,000 after buying 10 credits. NVIDIA is the backup. OpenCode's free models work only inside OpenCode. A paid mid-range model would cost about $2 a month at 5 words a day. Every AI result must be checked before it is shown.
- **Jailbreak (V2):** a friend's spare Kindle may be available in a few weeks. A GitHub project was tested on a jailbroken Kindle of the same model and firmware as Rohit's. Experiment on the spare, never on Rohit's own first.
- Picture version of the plan: https://claude.ai/artifact/2CFZzNW5NsSdPvjBbNANXP

## Next action
The two-week trial, planned for 26 December 2026 to 9 January 2027. Rohit reads, looks words up and practises. **Fix only what gets in the way, and add no features.** Remove Lemma from the laptop only when Rohit asks, and read "Removing Lemma" in [MANUAL.md](MANUAL.md) first.

After the trial, look at how it went with Rohit, using section 7 of the plan. Then build section 6 in order: plainer explanations with modern examples, then the browser extension. Kindle import waits for V2.

# Part 2. The plan



**Goal:** you read, look words up, and practise for up to 10 minutes. Everyword does everything else.

## 1. What your day looks like

**Reading a physical book.** Tap the Everyword icon on your phone. The search box is ready. Type the word or say it with your keyboard's microphone, read the meaning, go back to your book.

**Reading on your laptop.** Select a word and press your shortcut, as you do with Lemma now. The panel looks and works the same, but it is now part of Everyword.

**Reading on your Kindle.** Use its built-in dictionary as you do now. In V2, Everyword will collect the words by itself when you plug it into your laptop.

**When you have a few minutes.** Open Everyword and tap **Practise**. Stop whenever you like, or after 10 minutes when it stops by itself.

## 2. What you see

There are only two screens.

**Look up**

```
+------------------------------+
|  [ Type a word...          ] |
|                              |
|  wistful               (>)   |   (>) = hear it
|  sad in a quiet way, often   |
|  about something lost        |
|                              |
|  "She gave a wistful smile." |
|                              |
|  Worth learning              |
|                              |
|  [        Practise         ] |
|  Words you own: 47           |
+------------------------------+
```

Under each word is one of two notes:

- **Worth learning**
- **Just look it up**, with the reason, such as "very rare" or "old-fashioned". Tap it if you want to learn the word anyway.

**Practise**

- *A new word:* **Learn** or **Skip**.
- *A review:* try to remember, tap to see the answer, then **Got it** or **Not yet**.

That is every button you need.

## 3. What you never have to do

- Add a word to a list. Looking it up is enough.
- Choose a meaning. Everyword picks the main one, and you can change it if it is wrong.
- Decide when to review. Everyword works that out.
- Change settings. There are none at the start.
- Catch up. Missed days add no new cards, and a session is still at most 10 minutes. You never see a count of overdue cards.
- Start a program or make backups. Both are automatic.

## 4. How a word becomes yours

1. **Looked up.** It goes into your history. Nothing else happens until you open Practise.
2. **Offered.** After your reviews, you are offered up to 5 new words a day. Words you bookmarked come first, then words you looked up more than once, then the most useful of the rest.
3. **Learned.** First you see the word and recall its meaning. For common words it later turns around: you see the meaning, or a sentence with a gap, and recall the word. That second kind helps words come to you when you need them.
4. **Tested.** After about 90 days, the word appears in a sentence you have not seen in practice.
5. **Owned.** If you understand it there, it leaves your practice and your number goes up by one.

Small rules that work quietly:

- **One lookup is enough for a "worth learning" word.** It can be offered the next time you practise.
- Only "just look it up" words wait. They are offered after three lookups, or at once if you tap to learn them anyway.
- A skipped word returns only if you look it up three more times.
- If you miss a word four times, Everyword shows it differently, with a new example or a similar word to compare, and offers to drop it.
- If reviews fill the session, no new words are offered that day.

## 5. Build order

You can use the result of every step.

| Step | What you get | It is ready when |
|---|---|---|
| **1. Look up on your phone** | The first screen and your history. One command installs everything on the laptop, and it starts by itself from then on. Your existing Lemma words are copied in, so you don't start empty. Daily backups begin. | A meaning appears in under a second on home Wi-Fi |
| **2. Practise** | The second screen, with all the rules above | Closing halfway loses no answers, and missed days add no cards |
| **3. Omarchy panel** | Lemma's panel becomes Everyword's panel, using the same history as your phone. Its Practice button opens the Practise screen. | It does everything Lemma does today. Only then do we remove Lemma from your laptop. |
| **4. Cloud** | Your phone works anywhere, with the laptop off. The laptop panel still works without the internet. | Every row on the laptop is also in the cloud, and a word looked up on one appears on the other within a minute or so |
| **5. Two-week trial** | You just use it. We fix whatever annoys you. | You skip fewer than 1 in 5 offered words |

There is no checking homework for you. Your Learn and Skip choices show whether the "worth learning" advice is good.

## 6. After the trial

1. **Plain explanations and modern examples** written by free AI models and checked before you see them.
2. **Browser extension** for Brave and Firefox on the laptop, and Firefox on Android.
3. **Kindle import (V2).** Plug it in and your words arrive. It is ready when plugging it in twice adds nothing twice.
4. **Later:** the jailbroken Kindle, and maybe word families and a weekly story.

## 7. Is it working?

- **Words you own.** The main number, and the only one on screen.
- **Words remembered after 30 days.** If this is low, we improve the cards or offer fewer new words.
- **Days you practised.** If this is low, the app is too much effort, and we fix the app.

## 8. Keeping it from becoming a second job

- **One project, one install, one update command.** Nothing else to manage.
- **No forced updates.** If it works, you can leave it alone for a year.
- **No new features during the two-week trial.** We only fix what gets in your way.
- **No more tuning of the dictionary engine** unless wrong meanings bother you in real use.
- **A new feature must save you time or help you remember more words.** Otherwise we don't build it.

## 9. Technical notes (you can skip this)

- **One private repository, `everyword`,** with separate folders:

  | Folder | Contents |
  |---|---|
  | `dictionary/` | LexCore, copied in. Only what is needed to run and build it, not its research and audit scripts |
  | `learning/` | History, advice, flashcards and review timing |
  | `web/` | The Look up and Practise screens |
  | `omarchy/` | Lemma's panel, copied in and connected to the shared history |
  | `kindle/` | The Kindle reader, in V2. It never writes to the Kindle |

- **Folders stay independent inside.** The dictionary knows nothing about your history, so any folder can still be replaced or published separately later.
- **The old LexCore and Lemma repositories stay as they are,** as a safe copy. New work happens only in `everyword`.
- **The panel looks words up directly** in the laptop's own file. The cloud has the main file. The laptop sends its changes, and fetches the newest copy every minute. Offline, its changes wait in a list.
- **Choices:** Python on the system interpreter, one SQLite file, and the open-source `fsrs` package for review timing. Got it and Not yet map to its Good and Again ratings.
- **Personal data stays outside the repository.** Every lookup and answer is kept, so review timing can be recalculated later. Each card keeps its own copy of the definition.
- **Not kept:** books and sentences. A sentence is used once to guess the main meaning, then discarded.
- **To check on your devices:** the Kindle's history file and automatic detection (V2), the sound button in Firefox on Android, and whether the laptop's address on your Wi-Fi stays the same. A code you scan once will open the page on your phone.
