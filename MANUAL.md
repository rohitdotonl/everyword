# Everyword: running manual

For Rohit, after a break. Checked on 26 December 2026. [README.md](README.md) explains each feature.

## If you forgot everything

| What | Where |
| --- | --- |
| Everyword on your phone | **https://everyword-lm3c.onrender.com** |
| The computer it runs on | [`everyword-lm3c` in Render](https://dashboard.render.com/web/srv-dcnfpnkipgvc73cd854g) (service ID `srv-dcnfpnkipgvc73cd854g`) |
| The key, which is like a master password | [Environment page in Render](https://dashboard.render.com/web/srv-dcnfpnkipgvc73cd854g/env), named `EVERYWORD_KEY` |
| All the code, the plan and this manual | https://github.com/rohitdotonl/everyword (private) |
| The weekly copy of your words | https://github.com/rohitdotonl/everyword-words (private) |
| Is everything working? | Run `everyword status` on the laptop |

You only need your **GitHub** and **Render** logins. Everything else can be found from those two. **Check once that you can sign in to both from your phone,** without the laptop. If you use a code or passkey that exists only on the laptop, losing it would lock you out. Both sites can give you recovery codes to keep somewhere safe.

## How the parts connect

```mermaid
flowchart TB
    phone["Phone<br>Look up and Practise"]
    render["Render, always on<br>Phone page + main copy of your words"]
    laptop["Laptop<br>Omarchy panel + full copy of your words"]
    github["GitHub: everyword<br>All the code, no words and no key"]
    copy["GitHub: everyword-words<br>A weekly copy of your words"]
    phone <-->|internet| render
    render <-->|"sync, within about a minute"| laptop
    github -->|updates by itself| render
    github -->|everyword update| laptop
    laptop -->|once a week| copy
```

- **Laptop off?** The phone still works.
- **No internet?** The panel still works, and sends its words later. The phone page and Practise need the internet.
- **Code** is all in this one repository. These are kept outside it on purpose:

| Outside the repository | Where it is |
| --- | --- |
| Your words and their backups | On Render, in `~/.local/share/everyword` on the laptop, and in the `everyword-words` repository |
| The key | In Render, and in `cloud.json` in that same laptop folder |
| The dictionary, too big for GitHub's normal files | On Render, in `~/.local/share/dictionary` on the laptop, and a safe copy under [Releases](https://github.com/rohitdotonl/everyword/releases) |
| Your keyboard shortcut | `~/.config/hypr/bindings.lua` on the laptop |

## Everyday commands

Run these on the laptop.

| I want to | Command |
| --- | --- |
| Check that all is well | `everyword status` |
| Sign in a new phone or browser | `everyword link`, then scan the code. It works once, for 10 minutes |
| Get the newest version | `everyword update`. Render updates itself |
| Put back the newest backup | `everyword restore`. For an older one, add a date: `everyword restore 2027-01-31` |
| Repair the installation | `~/everyword/install.sh` |
| Repair the connection to Render | `everyword cloud https://everyword-lm3c.onrender.com`, then paste the key |
| Stop using the cloud | `everyword cloud --off`. Do this **before** deleting anything in Render |

You never have to update or make a backup yourself.

## Backups

- The laptop and Render each make a copy every day. They keep 30 days, then one a month for two years.
- Render also copies its whole disk every day and keeps 7 days. To use one, open the service, then **Disk**. This throws away everything newer, so use it only if the laptop is gone too. While you have the laptop, `everyword cloud --keep laptop` puts its words back in the cloud.
- **Once a week, the laptop sends a copy to a second private GitHub repository,** [everyword-words](https://github.com/rohitdotonl/everyword-words). So your words survive even if you lose both the laptop and Render. `everyword restore --github` puts the newest one back.
- `everyword restore` changes the words on the laptop **and** in the cloud. The words from before are kept in `~/.local/share/everyword/backups/before-restore.sqlite3`.

## When something goes wrong

**The phone says you are signed out.** Run `everyword link` on the laptop and scan the code.

**The page does not open.** Check the phone's internet, then open the service in Render. **Events** and **Logs** say what happened. **Manual Deploy** starts it again.

**`everyword status` says "NOT up to date".** Your words are safe and waiting on the laptop. The message says what to do. If it only says it can't reach the cloud, check the internet, then Render.

**The panel says that syncing or a copy has stopped.** It says this only after you have opened the panel on three days without success, so a holiday does not count. Run `everyword status`, which gives the reason and tries again. Often the answer is `everyword update`, or `gh auth login` if GitHub is signed out. Nothing is lost while it waits.

**The words on the laptop cannot be opened.** Run `everyword restore`. It fetches them from the cloud, and keeps the damaged file.

**The panel says "Some context checks are unavailable".** If this starts after a system update, Python probably has a new version, and the sentence models must be installed again for it. Ask an agent. Everything else keeps working.

**You lost your phone.** Sign every phone out by changing the key:
1. Run `openssl rand -hex 32` to make a new key. A key shorter than 32 characters stops Everyword from starting.
2. Put it in `EVERYWORD_KEY` on the [Environment page](https://dashboard.render.com/web/srv-dcnfpnkipgvc73cd854g/env), and save and deploy.
3. Run `everyword cloud https://everyword-lm3c.onrender.com`, paste the new key, and scan the code with your new phone.

**You lost your laptop.** Your words are on Render and your phone keeps working. But the laptop holds the key, and probably your GitHub and Render logins. So first, from your phone or any computer:
1. In [GitHub](https://github.com/settings/sessions) and in Render, sign out the lost laptop and change your passwords. Under [Applications](https://github.com/settings/applications) in GitHub, also revoke **GitHub CLI**.
2. In Render, change `EVERYWORD_KEY` on the [Environment page](https://dashboard.render.com/web/srv-dcnfpnkipgvc73cd854g/env) to a new one of at least 32 random letters and numbers, and save and deploy. The laptop can no longer reach your words in the cloud. **This signs your phone out too.** Signing in again needs the new laptop, or any computer with a terminal (see the next problem).

What is saved on the lost laptop can still be read by someone who gets into it. Then, on the new laptop:
1. Sign in to GitHub with `gh auth login`.
2. Install, then connect. Your words come back from the cloud.

```sh
gh repo clone rohitdotonl/everyword ~/everyword && ~/everyword/install.sh
everyword cloud https://everyword-lm3c.onrender.com
```

3. Add the keyboard shortcut again. The lines are in the [README](README.md#the-panel-on-your-laptop).

**You need to sign in a phone and have no laptop.** On any computer with a terminal, run this and paste the key:

```sh
read -rsp "Key: " KEY; curl -X POST -H "Authorization: Bearer $KEY" https://everyword-lm3c.onrender.com/sync/code
```

It prints a code. Within 10 minutes, open `https://everyword-lm3c.onrender.com/in#CODE` on the phone, with your code in place of `CODE`.

**Render is gone, and `everyword cloud --off` refuses.** That command needs the cloud, to fetch the newest words. Without it, the laptop still has everything up to its last sync. To carry on with the laptop alone:

```sh
mv ~/.local/share/everyword/cloud.json ~/.local/share/everyword/cloud-old.json
~/everyword/install.sh
```

**The laptop and Render are both gone.** On a new laptop, sign in with `gh auth login`, then get your words back from the weekly copy. You lose at most what is newer than that copy.

```sh
gh repo clone rohitdotonl/everyword ~/everyword && ~/everyword/install.sh
everyword restore --github
```

To start a new cloud from the laptop's words, follow [Move to the cloud](README.md#move-to-the-cloud).

## The dictionary's safe copy

The public files the dictionary was built from change, and [the biggest one](https://kaikki.org/dictionary/English/) is due to be removed. So a finished copy is kept in this repository, under [Releases](https://github.com/rohitdotonl/everyword/releases), and a new laptop downloads that. You have nothing to do.

- **Do not delete the release** named "Finished dictionary".
- **Keep this repository private.** The dictionary mixes sources with different licences, and some may not be shared.

## Removing Lemma

Everyword has its own copy of the code it took from Lemma and LexCore, so it does not need either repository. But it uses two things on the laptop that Lemma's installer put there:

| Keep | Why |
| --- | --- |
| `~/.local/share/dictionary` | **The dictionary itself. Without it the panel stops working** |
| `_lexcore_ettin`, inside `~/.local/lib/python3.*/site-packages`, if it is there | Runs the models that choose a meaning from a sentence |

| Can go | What it is |
| --- | --- |
| `~/.config/omarchy/plugins/lexcore.lemma` | Lemma's panel. An old installation may use another name |
| `~/.local/share/omarchy-dictionary` | Lemma's own history. Everyword has already copied it. Delete it last |

First check that no shortcut still uses Lemma: `grep -rn lemma ~/.config/hypr/` should print nothing.

The sentence models are optional, and are the only part that would still need the LexCore repository on a new laptop. Without them the panel works, but it is less good at choosing the meaning that fits a sentence.

## What it costs, and how to stop

About **$7.25 a month**: $7 for the computer and $0.25 for the disk (December 2026). Your Render credits pay first, then your card. Another app of yours uses the same credits. See **Billing** in Render for what is left and when it expires.

To stop paying, in this order:
1. Run `everyword cloud --off`, and check with `everyword status`. This brings all your words to the laptop.
2. In Render, open **Blueprints**, then **everyword**, and disconnect it in its settings. A Blueprint is the setup file Render follows. If it stays connected, it can create the service again, and the cost with it.
3. Open `everyword-lm3c`, and delete the service in its settings. This deletes the cloud's copy of your words.
4. Run `everyword link` to connect your phone to the laptop. It then works only on your home Wi-Fi, with the laptop on.

## Handing this to another agent

Give it access to the `everyword` repository and say: "Read AGENTS.md first." That file leads to everything else. The agent does not need these chats, the LexCore or Lemma repositories, or your key. Never paste the key into a chat.
