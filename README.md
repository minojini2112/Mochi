# Mochi 🍡

[![License: MIT](https://img.shields.io/badge/License-MIT-pink.svg)](LICENSE) ![Platform: Windows](https://img.shields.io/badge/platform-Windows-blue) ![Python 3.10+](https://img.shields.io/badge/python-3.10%2B-green) [![Release](https://img.shields.io/github/v/release/minojini2112/Mochi?color=ff69b4)](https://github.com/minojini2112/Mochi/releases)

**Open source** · An AI desktop companion for Windows. Free to use, change and share under the MIT License.

Mochi is your desktop companion: a little animated character that lives on the
Windows desktop, listens, thinks, and does things on the laptop.

![Mochi's moods](mochi-moods-preview.png)

▶️ Demo videos: [narrated walkthrough](docs/mochi-narrated-demo.mp4) (simulated screen) · [real app recording](docs/mochi-demo.mp4)

### Highlights

- 🎙 **Voice**: say "Hey Mochi" (offline wake word) or press Ctrl+Alt+M, and Mochi talks back.
- 🧠 **Brain**: Google Gemini by default, or a free offline model through Ollama.
- 🖐 **Hands**: opens apps, manages files and windows, changes volume and brightness, with undo.
- 🌐 **Web and browser**: searches, summarises pages and fills in forms in its own browser window.
- 👀 **Eyes**: explains what's on your screen when you ask.
- 📅 **Agent**: reminders, a morning brief, documents and saved routines, plus Gmail and
  Calendar and a Telegram phone remote (beta, one-time setup).
- 🛡 **Safe by design**: Allow cards before risky steps, an emergency stop, undo and an action log.
  Your data stays on your laptop.

## Contents

- [Quick start](#quick-start)
- [Requirements and setup](#requirements-and-setup)
- [Running Mochi](#running-mochi)
- [Features](#features)
- [Project layout](#project-layout)
- [Roadmap](#roadmap)
- [Contributing](#contributing)
- [Security](#security)
- [License](#license)

## Quick start

1. Double-click **`setup.bat`** (once, and again after each update). It installs everything,
   including the offline "Hey Mochi" listener.
2. Double-click **`run.bat`**. Mochi appears in the bottom-right corner.
3. The first time, Mochi says hello and asks what to call you. Type your name and it remembers
   it. You can change it any time by saying "call me ..." (or set `"user_name"` in
   `data\settings.json`).
4. Click Mochi to chat, press **Ctrl+Alt+M** to talk, or just say **"Hey Mochi"**.

If something goes wrong, use **`run_debug.bat`** to see error messages.

After updating Mochi, run **`setup.bat`** again to install the new parts (browser control,
Google, documents). Gmail/Calendar and the phone remote need a one-time setup: see Phase 7.

## Requirements and setup

1. Install **Python 3.10 or newer** from https://www.python.org/downloads/
   and tick **"Add python.exe to PATH"** during install.
2. Double-click **`setup.bat`** in this folder. It creates a private `.venv`
   and installs PySide6.

## Running Mochi

- Double-click **`run.bat`**. Mochi appears in the bottom-right corner.
- If something goes wrong, use **`run_debug.bat`** instead. It keeps a console
  window open so you can see error messages.
- Manual way: `.venv\Scripts\activate` then `python main.py`.

## Features

Mochi was built in phases. Each one adds a new ability.

### Phase 1: the living character

What works now:
- Mochi floats on the desktop in a frameless, transparent window, always on top.
- Drag Mochi anywhere. The position is remembered next time.
- Mochi breathes, blinks, and its eyes follow your mouse. Hover to get a happy face.
- Moods with their own animation: idle, listening, thinking, speaking, working, success, error.
- Click Mochi to open a small chat window. Click again (or Esc, or ✕) to close it.
- Microphone indicator: press 🎙 in the chat and a red mic badge pulses next to Mochi.
  (See Phase 3 for voice.)
- Right-click Mochi, or the tray icon near the clock, for: Open chat, Hide/Show,
  Always on top, Show all moods, Quit.

In the chat, `help`, `demo`, or a mood name such as `working` still work instantly.

### Phase 2: the brain

Mochi now really talks. By default it thinks with **Google Gemini** (online, fast and smart),
and it can switch to a free offline model through [Ollama](https://ollama.com).

- Replies stream into the chat as Mochi "speaks", with thinking and speaking animations.
- Mochi knows your name, knows the date and time, and remembers the
  last 20 exchanges, even after a restart.
- Say **"remember that ..."** to save a fact (for example "remember that my exam is on Friday").
  Ask **"what do you remember about me"** to see them, or **"forget everything"** to wipe them.
- Right-click Mochi and choose **Start a fresh chat** to clear the conversation.
- If Gemini is busy, Mochi automatically tries a backup Gemini model. Problems
  (no internet, bad key, quota used up) get a friendly "oops" message.

#### Brain settings

Settings live in `data/settings.json` (created on first run, never shared):

```json
{
  "provider": "gemini",
  "gemini_api_key": "your key here",
  "gemini_models": ["gemini-3.5-flash", "gemini-3.1-flash-lite"],
  "ollama_url": "http://localhost:11434",
  "model": "llama3.2",
  "temperature": 0.7,
  "remember_turns": 20
}
```

- Get or change a Gemini key at https://aistudio.google.com/apikey. Restart Mochi after editing.
- **Offline mode:** install Ollama (https://ollama.com/download/windows), run
  `setup_brain.bat`, then set `"provider": "ollama"` and restart Mochi.

Memory and chat history are plain files in `data/` (`memory.json`, `history.json`).
You can open, edit or delete them.

### Phase 3: voice

- **"Hey Mochi"**: say it, then your request. Mochi listens offline (nothing leaves the
  laptop until it hears its name), records until you pause, then understands you with Gemini.
  Toggle it in the right-click menu. It's a small offline model, so if it misses you, speak
  clearly, or use the hotkey.
- **Push-to-talk: Ctrl+Alt+M** works anywhere, even when Mochi's chat is closed. Press it,
  talk, and pause. Pressing it again finishes early. The 🎙 button in the chat does the same.
- **Mochi talks back** with a cute natural voice when you spoke to it (turn off with
  "Speak replies out loud" in the menu). If the online voice isn't reachable it uses the
  built-in Windows voice.
- While listening, the mic badge next to Mochi glows red.

### Phase 4: hands (doing things on the laptop)

Just ask in plain words. Mochi plans the steps, does them, checks the result and tells you.

- **Apps and windows**: "open Spotify", "close Notepad", "maximize Chrome", "show the desktop",
  "what apps are open?"
- **Files**: "move all the PDFs in Downloads to a new folder on my Desktop", "find my resume",
  "what's in Documents?", "make a folder called Projects", "write a shopping list into
  Desktop/list.txt", "delete old.zip" (goes to the Recycle Bin)
- **Typing**: "open Notepad and type a poem about cats", "press ctrl+s"
- **System**: "volume to 30", "mute", "next song", "brightness 60", "how's my battery?",
  "open Wi-Fi settings", "lock the laptop"
- Anything else: Mochi can run a PowerShell command, but always shows it and asks first.

**Safety**
- **Permission card**: before risky steps Mochi shows exactly what it will do, with
  **Allow** and **Not now**. Choose how careful it is with right-click > *Ask before acting*:
  *any change* / *risky things* (default) / *only deleting or commands*.
- **Plan preview**: multi-step tasks show the plan in the chat as Mochi works.
- **"Mochi, stop!"**: say it, type "stop", press **Ctrl+Alt+S**, or click the red **Stop**
  button. Mochi drops the task at once.
- **Undo**: say "undo that" (or right-click > *Undo my last task*) to reverse Mochi's last
  task: files moved back, new folders removed, files restored, apps closed.
- **Action log**: everything Mochi does is written to `data\actions.log`
  (right-click > *Show what I've done*).

### Phase 5: web

- "What's the weather in Colombo?", "latest news about ...", "who won the match?" Mochi
  searches the web and answers with sources.
- "Summarise this page: https://...", "open YouTube", "search YouTube for lo-fi music".

### Phase 6: eyes

- "What's this error on my screen?", "explain what I'm looking at", "read the text in this
  window". Mochi takes a screenshot only when you ask, sends it to Gemini, and explains.

### Phase 7: a real agent

These need Gemini as Mochi's brain (the default). Run `setup.bat` again first.

#### Browser control
"Fill in this form on ...", "book a table for two at 7 on ...", "add the cheapest USB-C cable to
my cart on ...". Mochi opens **its own browser window** (Microsoft Edge, or Chrome) and clicks,
types and picks options itself, reading the page after every step.

- **Final steps always ask first.** Buying, ordering, paying, booking, sending, posting, deleting
  or submitting goes through an Allow card that says exactly what will happen (item, price, date).
- **Mochi never types passwords, PINs, codes or card numbers.** It asks you to type those into its
  browser window yourself, then carries on.
- Mochi's browser keeps its own profile in `data\browser-profile`, so you sign in to a site once
  and stay signed in. Want Chrome instead? Set `"browser": "chrome"` in settings.

#### Reminders, routines and the morning brief
- "Remind me at 6 to study", "remind me in 20 minutes to check the oven",
  "remind me every weekday at 8 to take my vitamins".
- Routines Mochi does itself: "every day at 9pm, play my sleep playlist".
- **Morning brief**: "give me my morning brief", or "set up my morning brief at 7:30, I live in
  Colombo". You get the weather, today's calendar, unread email, reminders and top news, and
  Mochi reads it out.
- "What reminders do I have?", "cancel the study reminder". Right-click > *My reminders and
  routines* shows them too. They're saved in `data\reminders.json`, and anything missed while
  the laptop was off pops up when Mochi starts (a missed morning brief is skipped, not run at 4 pm).

#### Gmail and Google Calendar (beta)

> **Beta:** needs a one-time setup and hasn't been tested as widely as the rest of Mochi yet. If something doesn't work, please [open an issue](https://github.com/minojini2112/Mochi/issues/new/choose).
"Any important emails today?", "read the email from Alex", "draft a polite reply saying I'll be
late", "what's on my calendar tomorrow?", "add Physics exam on Friday at 9am".

Mochi writes replies as **drafts** in Gmail. It sends only when you say "send it", and even then
shows an Allow card with the recipient first. Calendar events it adds can be undone.

**One-time setup (about 5 minutes):**
1. Go to https://console.cloud.google.com, sign in, and create a project (any name, e.g. "Mochi").
2. Under **APIs & Services > Library**, enable **Gmail API** and **Google Calendar API**.
3. Open **Google Auth Platform** (the OAuth consent screen). Fill in the app name and your email,
   choose **External**, and under **Audience** add your own Gmail address as a **test user**.
4. Under **Clients**, create a client of type **Desktop app**, then **Download JSON**.
5. Save that file as `data\google_credentials.json` in Mochi's folder.
6. Ask Mochi about your email. A browser tab opens once to sign in and allow access. Google may
   warn that the app isn't verified: that's expected for your own private app (click *Continue*).

The sign-in is kept in `data\google_token.json` (delete it to sign out). While the app is in
"Testing" mode Google may ask you to sign in again about once a week.

#### Proactive help
Mochi now notices things on its own and offers help (without stealing your keyboard focus):
- **Low battery** while unplugged ("Battery's at 18%! Want me to dim the screen?").
- **Breaks**: after about 50 minutes at the laptop without a 5-minute break, "take a break, Sam!" (with your name).
- **Errors**: when a window titled with an error, crash or "Not responding" comes to the front,
  Mochi offers to look at your screen and help. (It only reads the window title. It never takes a
  screenshot unless you say yes.)
- **Shortcut ideas** from your habits (see below).

Turn it all off with right-click > *Proactive tips*, or fine-tune it in settings.

#### Saved workflows (routines you run by name)
- Do something once, then: "save that as a routine called start project".
- Or describe it: "make a routine called start project: make a folder on my Desktop with the
  project name, open it in VS Code and create main.py".
- Then: "run start project for Snake". Parts that change (like the project name) are asked for
  or filled in. Every step still follows the usual permission rules, log and undo.
- Saved in `data\workflows.json`.

#### Documents
- "Summarise Downloads/lecture3.pdf in 5 bullet points" (scanned PDFs work too, read by Gemini).
- "Turn Documents/notes.txt into slides" makes a PowerPoint deck with Mochi-pink accents and
  speaker notes.
- "Write a one-page report on renewable energy and save it to Documents" makes a Word document.
- Reads PDF, Word (.docx), PowerPoint (.pptx) and text files. Undo removes a file Mochi made, or
  puts back the old one it replaced.

#### Long-term memory of your habits
Mochi learns which apps you use, at what time of day, and which tasks you ask for often. It uses
this to personalise its help and to suggest shortcuts, like "You usually open VS Code and Spotify
first thing. Want a *start my day* routine?".
- It records only app names and minutes (never what's in your windows), only on this laptop, in
  `data\habits.json`.
- "What have you learned about my habits?" shows it. "Forget my habits" clears it.
  `"learn_habits": false` in settings turns it off.

#### Phone remote (Telegram) (beta)

> **Beta:** needs a one-time setup and hasn't been tested as widely as the rest of Mochi yet. If something doesn't work, please [open an issue](https://github.com/minojini2112/Mochi/issues/new/choose).
Message Mochi from your phone and it runs the task on your laptop: "what's my battery?",
"open Spotify and play lo-fi", "remind me at 6 to study", "any new emails?". Anything that needs
permission shows **Allow / Not now** buttons on your phone (and the usual card on the laptop).
Send "stop" to stop. Reminders and the morning brief are also sent to your phone.

**One-time setup:**
1. In Telegram, open **@BotFather**, send `/newbot`, and follow the steps. Copy the **token** it
   gives you.
2. Put it in `data\settings.json` as `"telegram_bot_token": "..."` and restart Mochi.
3. Open your new bot in Telegram and send it any message. It replies with your user id.
4. Put that number in settings as `"telegram_user_id": 123456789` and restart Mochi again.

Only that one Telegram account can control Mochi; messages from anyone else are ignored. From
the phone Mochi is never less careful than "Ask before risky things", and it ignores messages
that were sent while the laptop was asleep. Mochi needs to be running (and the laptop awake) to
answer. WhatsApp isn't supported: it has no free, personal bot API like Telegram's.

#### Agent settings
All in `data/settings.json` (new keys are added automatically the first time Mochi starts):

| Setting | What it does |
| --- | --- |
| `city` | Home city for the weather (e.g. `"Colombo"`) |
| `news_country` | 2-letter country for news headlines (e.g. `"LK"`, `"GB"`, `"US"`) |
| `morning_brief_time` | Daily brief time like `"07:30"` (empty = off). Easier: just ask Mochi |
| `proactive` | `true`/`false`: all proactive tips |
| `nudge_battery`, `low_battery_percent` | Low-battery warning and its level (default 20) |
| `nudge_breaks`, `break_after_minutes` | Break reminders and after how long (default 50) |
| `nudge_errors` | Offer help when an error window appears |
| `habit_tips`, `learn_habits` | Shortcut ideas, and learning habits at all |
| `browser` | `"msedge"` (default), `"chrome"` or `"chromium"` |
| `telegram_bot_token`, `telegram_user_id` | Phone remote (see above) |
| `telegram_reminders` | Also send reminders and routine results to your phone |

## Project layout

```
main.py                 entry point
mochi/
  app.py                wires everything together (state, windows, tray)
  config.py             name, sizes, colours
  core/state.py         Mochi's state machine (idle, listening, thinking, ...)
  ui/character.py       the animated character, drawn live
  ui/companion.py       floating frameless always-on-top window
  ui/chat_window.py     the conversation panel
  brain/brain.py        runs each request on a worker thread, emits reply chunks
  brain/llm.py          Gemini + Ollama clients (streaming, fallbacks, health checks)
  brain/persona.py      Mochi's personality / system prompt
  brain/memory.py       chat history + facts about you (data/*.json)
  brain/placeholder.py  instant built-in commands (help, demo, moods)
  brain/agent.py        task agent: plan, permission, run tools, verify, undo, log
  voice/engine.py       microphone, "Hey Mochi" (Vosk, offline), recording, transcription
  voice/tts.py          Mochi's voice (edge-tts, falls back to Windows voice)
  voice/hotkeys.py      global hotkeys (push-to-talk, stop)
  tools/apps.py         open/close/arrange apps and windows
  tools/files.py        find/open/create/move/copy/delete/read/write files
  tools/system.py       volume, media, brightness, battery, settings, lock, PowerShell
  tools/keyboard.py     type text, press shortcuts
  tools/web.py          web search, read pages, open links
  tools/screen.py       screenshot + explain
  tools/browser.py      Mochi's own browser: read pages, click, type, final steps need Allow
  tools/reminders.py    reminders, routines, weather, morning brief
  tools/google.py       Gmail (read, draft, send with Allow) and Google Calendar
  tools/docs.py         read PDFs/Word/PowerPoint, make slide decks and documents
  tools/workflows.py    saved routines you can rerun by name
  tools/habits.py       show or forget learned habits
  services/scheduler.py fires reminders and routines on time
  services/proactive.py battery, break and error nudges, habit tips
  services/habits.py    learns favourite apps and frequent tasks (data/habits.json)
  services/telegram.py  phone remote over Telegram
```

Every other part of Mochi only calls `state.set(MochiState.X)`; the character
and chat window react on their own, so new abilities get animations for free.

## Roadmap

1. **Living character** (done): floating window, moods, chat, mic indicator.
2. **Brain** (done): real conversation (Gemini, or Ollama offline), knows your name, remembers context.
3. **Voice** (done): "Hey Mochi" wake word, push-to-talk hotkey, speech-to-text, Mochi talks back.
4. **Hands** (done): open apps, manage files and windows, system settings. Multi-step tasks that
   Mochi plans, runs and checks itself. Safety: permission levels, a plan preview before
   risky steps, undo where possible, a "Mochi, stop!" emergency stop, and an action log.
5. **Web** (done): search and browse for you, summarise pages.
6. **Eyes** (done): understand the screen ("explain this error on my screen").
7. **Agent** (done): browser control, reminders and morning brief, proactive help, saved
   workflows, documents, habit memory. Gmail and Calendar and the Telegram phone remote are in beta.
8. **Next**: developer helper (VS Code and terminal tasks), clipboard helper, a settings panel,
   start with Windows.

## Contributing

Contributions are very welcome: bug fixes, new tools, animations, translations and docs.
Read [CONTRIBUTING.md](CONTRIBUTING.md) to get started, and use the
[issue templates](https://github.com/minojini2112/Mochi/issues/new/choose) to report a bug or
suggest a feature. Changes are listed in [CHANGELOG.md](CHANGELOG.md). Please follow the
[code of conduct](CODE_OF_CONDUCT.md).

## Security

Mochi can act on your computer, read your email and take commands from your phone, so security
matters. Please don't report security problems in public issues: see [SECURITY.md](SECURITY.md)
for how to report them privately.

## License

Mochi is open source under the [MIT License](LICENSE): you can use, change and share it freely.

Your own settings, keys, memory and habits stay in the `data` folder on your laptop and are never
part of the repository.
