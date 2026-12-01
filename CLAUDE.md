# Roxxe: notes for Claude (read this first)

Roxxe (it used to be called Click/Clicky) is a private AI "computer buddy" for the owner's **2018 MacBook Pro**
(Intel i9, 32 GB RAM, AMD Radeon GPU, macOS). It chats, remembers things, sees the screen, does things on the Mac and
teaches by pointing. Everything runs on the Mac by default.

## How to work with the owner (important)

- **Talk in plain English.** The owner is a beginner. No jargon; if you must use a technical word, explain it.
  Give Terminal commands one per code block so each can be copied on its own.
- **Never upload (git push) unless the owner clearly asks.** "Save it for later" means commit locally only.
  Never start a new release or "new model" unless asked.
- **Don't lose features.** Fix things without removing what already works.
- **Test on this Mac for real.** Past versions passed tests on a Linux cloud machine but broke on the Mac (music,
  homework, Terminal lessons). Before saying something works, run it on this Mac and see it work. Be honest about what
  you could and couldn't check.
- **Speed matters:** the first words of an answer should appear in under 1 second.
- Commit messages: plain description, no AI model names in them.

## Rules Roxxe must always keep (privacy and safety)

- "Stop" must stop everything Roxxe is doing.
- Lessons **point** at things and never click for the person.
- Never record typing (it only checks how long the text in a field is). Never read password managers, banking apps or
  other blocklisted apps. The clipboard history never keeps passwords or secrets.
- Screen memory asks for permission once. Calls: Roxxe asks on **every** call ("make sure everyone's OK with it");
  call sound is never saved, only text until the summary is made.
- Sending messages and emptying the trash always ask first. Email is only ever a draft (the person presses Send).
- Never put secrets (passwords, API keys) in the code or commits. Keep the owner's email address private.

## The parts

| Folder | What it is |
| --- | --- |
| `pi-hub/` | The "hub": the chat app and brain (Python, FastAPI). `app/orchestrator.py` decides how each message is handled; `app/think.py` sorts questions (fact, math, current events...); `app/language.py` turns requests like "open Notes and write..." into steps; `app/assist.py`, `app/buddy.py`, `app/imagine.py`, `app/crossapp.py`, `app/guides.py`/`tutor.py` (lessons); `app/static/` is the chat web page. |
| `pc-companion/` | The Mac app (Python + Qt): the orb, mini chat, full chat window, pointing cursor, suggestion cards. `companion/app.py` (main), `skills.py` (things it does on the Mac: open apps, play music, type, pen writing...), `brain.py` + `ideas.py` (proactive suggestions), `calls.py` + `livehear.py` (call summaries and dings), `listen.py` (note taking), `voice.py`, `wakeword.py` ("Hey Roxxe"), `handwrite.py` (pen), `server.py` (talks to the hub). |
| `engine/` | Roxxe's own AI engine (runs the small language models, 4-bit, with a Metal GPU path). |
| `packaging/Roxxe.spec` | Builds the single Roxxe.app. Bundle id `app.roxxe.assistant`. |
| `.github/workflows/build-mac.yml` | When code is pushed to `main`, GitHub builds `Roxxe-Intel.dmg` and publishes it as a release (`build-N`). |
| `tools/evals/` | Benchmarks for speed and smarts (`bench.py`, `harness.py`). |
| `TODO.md` | What each version added and the honest list of known limits. Keep it updated. |

The hub and the Mac app talk over a local connection. The hub asks the Mac app to do things with
`deps.link.request("<service>", "<action>", {...})` (for example `"skills", "run"` with a plan of steps, or
`"screen", "context"` to read the screen).

## Running and testing on this Mac

- Installed app: `/Applications/Roxxe.app`. Its settings, logs and data are in
  `~/Library/Application Support/Roxxe/` (`companion.log`, `crash.log`). Check these first when something fails.
- Quit it completely:
  `pkill -9 -f Roxxe; pkill -9 -f Click`
- Reset its Mac permissions (it asks again next launch): `tccutil reset All app.roxxe.assistant`
- Run from the source code instead of the installed app: first `bash pc-companion/scripts/install-mac.command`
  (once), then `bash scripts/try-on-mac.command` (hub + Mac app together, chat at http://127.0.0.1:8080).
- Tests:
  - hub: `cd pi-hub && python3 -m pytest -q` (about 171 tests)
  - Mac app: `cd pc-companion && python3 -m pytest -q` (about 66 tests)
  - engine: `cd engine && python3 -m pytest -q`
- Mac permissions Roxxe needs (System Settings > Privacy & Security): Screen Recording, Accessibility,
  Input Monitoring, Microphone, Speech Recognition, Automation (to control Music, Notes, Mail...).
  A missing permission is a very common reason a feature "does nothing".

## What's broken right now (start here)

The owner uses Roxxe every day and says it feels "dumb" and many features don't work. Reported broken:

1. **Music** ("play ..." does nothing or the wrong thing). Look at `play_music`/`music_control` in
   `pc-companion/companion/skills.py`; check the Automation permission for Music and how songs are searched.
2. **Homework** ("do my homework in Pages" / "...with the pen"). Flow: `_homework` in `pi-hub/app/orchestrator.py`
   reads the screen, the model writes answers, then the `type_text` or `handwrite` skill writes them. Each part can fail
   (screen reading, wrong answers from a small model, typing permission, pointer position).
3. **Terminal lessons** ("show me how to use the Terminal"). Lessons point at buttons, but Terminal is almost all
   typing, so they need a "type this command, here's what it does" style instead.
4. **It feels dumb in general.** The local models are small (Qwen 2.5 3B/7B class) on an Intel Mac. A big
   improvement under discussion: keep the local model for quick/private things and let the owner opt in to a
   powerful online AI for the hard jobs (homework, plans, understanding the screen, lessons). Ask the owner before
   building this: it sends some requests off the Mac and needs an API key that usually costs money.

Suggested approach: pick the owner's top ~5 everyday features, make each one work every time **on this Mac**, then
improve the brain. Fix before adding anything new.

## Version history (short)

- v1.29-v1.31: renamed to Roxxe; memory and screen "buddy"; call summaries; teach-once workflows; proactive
  suggestions; faster engine (first word under 1 s).
- v1.32: "show me" crash fixed; orb tucks into the screen edge after 30 s (top corner brings it back); current
  information from the web; lid-closed note taking; multi-step tasks; 300+ suggestion ideas; features 21-40; new
  look; small chat continues in the full chat.
- v1.33: morning fortune cookie; call dings for your name/keywords; plans for big goals (Roxxe does its steps, yours
  go on the to-do list); "watched a how-to video, want to do it?"; homework (typed or pen).
- v1.34: call dings in about 1 second (live on-device speech recognition, 3-second fallback).
- Latest installer: https://github.com/biggjaxs/click/releases (newest `build-N`, file `Roxxe-Intel.dmg`).
