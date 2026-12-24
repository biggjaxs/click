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
- Sending messages and emptying the trash always ask first. Email is a draft unless the person says "Send it" in the
  chat for that one email (Gmail plugin); Slack and Discord posts ask the same way. Batch emails are only ever drafts.
- Plugin keys and sign-ins live only in the Mac's Keychain (connectors.py), never in files, settings, logs or chat.
- Never put secrets (passwords, API keys) in the code or commits. Keep the owner's email address private.

## The parts

| Folder | What it is |
| --- | --- |
| `pi-hub/` | The "hub": the chat app and brain (Python, FastAPI). `app/orchestrator.py` decides how each message is handled; `app/think.py` sorts questions (fact, math, current events...); `app/language.py` turns requests like "open Notes and write..." into steps; `app/assist.py`, `app/buddy.py`, `app/imagine.py`, `app/crossapp.py`, `app/guides.py`/`tutor.py` (lessons); `app/static/` is the chat web page. |
| `pc-companion/` | The Mac app (Python + Qt): the orb, mini chat, full chat window, pointing cursor, suggestion cards. `companion/app.py` (main), `skills.py` (things it does on the Mac: open apps, play music, type, pen writing...), `brain.py` + `ideas.py` (proactive suggestions), `calls.py` + `livehear.py` (call summaries and dings), `listen.py` (note taking), `voice.py`, `wakeword.py` ("Hey Roxxe"), `handwrite.py` (pen), `server.py` (talks to the hub). |
| `engine/` | Roxxe's own AI engine (runs the small language models, 4-bit, with a Metal GPU path). |
| `packaging/Roxxe.spec` | Builds the single Roxxe.app. Bundle id `app.roxxe.assistant`. |
| `packaging/Roxxe-windows.spec`, `packaging/windows/`, `.github/workflows/build-windows.yml` | The Windows version (branch `feature/windows`). Every green build goes on a PRE-release `windows-N` (the site's Windows download); never a normal release, which the Mac download and updates use. Windows-only code: `companion/winsys.py`, `winskills.py`, `winkeys.py`, `app/winvault.py`, `shared/click_protocol/winfix.py`. |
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

v1.35 work (Dec 1) fixed the owner's top 5 (music, memory, chat, lessons incl. Terminal, homework) and most of the
Phase 1 report card; see TODO.md "v1.35". Homework pages: tools/live/homework_check.py (it uses the screen, so it waits until the Mac is idle). Test any change for real with `tools/live/run-source.sh` (runs Roxxe from
this folder, quitting the installed app), `tools/live/wait-ready.sh`, then `tools/live/ask.py "..."` (chats like the
chat window) and `tools/live/lessons_check.py` (where the pointer really lands).

Still open:
1. **Smarts are limited by the small local models.** v1.35: smarts 30/33 -> 32/33, but explanations on the 3B model
   start in about 1.0-1.2 s. Dec 13: the owner chose smarter, so Smart mode (Qwen3.5 9B)
   was on for explanations and stories too; Dec 23: the owner found it far too slow, so it now only does puzzles, school maths and "think hard" (Settings > Chat can turn it back on for the rest). "Think hard: ..." gives it about
   2 minutes. The owner ruled out any online brain (Dec 13): everything stays on this Mac, so don't offer
   docs/smart-brain-proposal.md again.
2. **Not checked on the Mac**: call summaries/dings in a real call, listen & take notes, video-to-action, pen
   homework, Ctrl+Alt+Esc and Cmd+Shift+Space (need the installed app's keyboard permission). To see the mini chat
   from the source run: `ROXXE_OPEN_TILE=1 tools/live/run-source.sh`.
3. **Signing** (fixed Dec 21): Roxxe signs each new build with this Mac's own key (selfsign.py, no password box), so
   macOS sees every update as the same app and keeps its permissions. The bug was that it only tried once per
   version number (1.34.0) and every later build shared that number. When installing a local build by hand, sign it
   first (Signer.sign) or let Roxxe re-sign itself on first open from /Applications.
4. Safari history needs Full Disk Access (Roxxe now says so). Time Machine isn't set up on this Mac.
5. Round-2 features (math engine, flashcards, clarifying questions, coding, Safari helper, job applications, coupons,
   homework in any app) are in TODO.md "v1.35 round 2" with their honest limits. Weakest: guided lessons on complex
   websites (small model). Test helpers: `ROXXE_OPEN_TILE=1`, `ROXXE_SELFCHECK=1`, `ROXXE_TUCK_S=6` with run-source.sh.
6. The macOS keyboard shortcuts (Cmd+Shift+Space, Ctrl+Alt+Esc) can't be tested from the source run (no Input
   Monitoring for it); test them in the installed app after a release.

## Version history (short)

- v1.29-v1.31: renamed to Roxxe; memory and screen "buddy"; call summaries; teach-once workflows; proactive
  suggestions; faster engine (first word under 1 s).
- v1.32: "show me" crash fixed; orb tucks into the screen edge after 30 s (top corner brings it back); current
  information from the web; lid-closed note taking; multi-step tasks; 300+ suggestion ideas; features 21-40; new
  look; small chat continues in the full chat.
- v1.33: morning fortune cookie; call dings for your name/keywords; plans for big goals (Roxxe does its steps, yours
  go on the to-do list); "watched a how-to video, want to do it?"; homework (typed or pen).
- v1.34: call dings in about 1 second (live on-device speech recognition, 3-second fallback).
- v1.36 (Dec 22, business): seat codes, rules & reminders, training programs, team workflows, value report,
  Apple-style Settings with accounts and feedback, in-app updates (updater.py), start-up animation (intro.py),
  website-only company study (pagereader.py). See TODO.md.
- v1.37 (Dec 22, later): website seat codes (early access, invite code, no payments yet), redesigned setup window,
  first-steps card (managers/employees), answer source chips, Help/Contact/Privacy/Terms, Chats page, much more
  customizing, calmer and quicker app, wake after rest. See TODO.md.
- Dec 22 evening: dictation pill (click, talk, clean text typed in any app; dictate.py + pi-hub dictation.py), calmer
  AI helpers page, spacing pass, chat memory check. See TODO.md.
- Dec 24: managers start with an early access code and invite people from inside Roxxe (no buying on the site for now);
  Roxxe knows where things are on each kind of computer. See TODO.md.
- Latest installer: https://github.com/biggjaxs/click/releases (newest `build-N`, file `Roxxe-Intel.dmg`).
