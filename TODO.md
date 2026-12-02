# Roxxe: what it can't do yet (to fix later)

Written after v1.26 (build-53), updated for v1.35. Each item says what's wrong, what we know, and an idea for the fix.
The test benches in `tools/evals/` (see the bottom) measure most of these with the real AI models.

## v1.35 (in progress, not uploaded yet): everything checked on the real Mac (2018 MacBook Pro, Intel)

Each item was tried on this Mac through the live chat (tools/live/ask.py) and the real result checked (Music's
player, Notes, Reminders, TextEdit, the Terminal window, what's under Roxxe's pointer).

Fixed:
- **Replies say what really happened** (no more blind "Done": "Drake isn't in your library...", "no such playlist").
- **Music**: songs not in the library really play from Apple Music (checked 6/6 and 8/8 end to end); artist mixes
  (broken since Nov 27); missing playlists named; genres; casual wordings ("somthin by"); much faster.
- **Memory**: instant answers from saved facts, typos ok; learns what you say about yourself (it never did on Intel
  Macs); a new value replaces the old; honest "I don't know your X yet"; "save this to my brain: ..." saves your words.
- **Terminal lessons**: you type, Roxxe watches the Terminal window and checks each command (never types itself).
- **Lessons**: crash when typing in Roxxe mid-lesson fixed; named menus, keyboard steps, Dark Mode, wallpaper, Trash;
  10 common lessons checked with what's really under the pointer. "Click" no longer says "Roxxe".
- **Homework**: reads the document's exact text, the calculator does the math, every question answered, words answers
  checked on the web, typed under "Answers:" (TextEdit 4/4, 5/5; Notes 3/3).
- **"mac" requests were blocked by the protocol**: forgotten tabs, backup check, file recovery, copy-again, focus
  hiding all work again. Backup check found: Time Machine isn't set up on this Mac.
- Weather (Open-Meteo, real), talking styles incl. "talk normal", big-goal plans (no more "open app A Dropshipping
  Business"), file search (1 s, names first), email drafts without a contact, find-only duplicates, workflow list,
  connections, screen buddy (exact app and window), research progress and streaming, focus minimum explained.
- Tidying folders and moving duplicates always ask first, even with "Always allow" (209 files in Downloads were
  sorted on Dec 1 at 6:55 without a question).

Smarter (Phase 3, measured with tools/evals/bench.py, "before-v135" vs "after-v135"):
- Smarts 30/33 -> 32/33 (3B model for explanations and personal answers; exact day math; homework/word problems
  with the calculator). Memory 6/6, instant. Follow-ups 7/10 questions, 7/7 actions.
- 113 real-world phrasings (typos, slang, "remind me 2", "can u", "tmrw") all reach the right feature (tests).
- Trade-off: explanation answers start in about 1.0-1.2 s on the 3B model (quick questions stay at about 0.5 s);
  first word under 1 s went 26/28 -> 23/28. The owner decides: smarter or faster explanations.
- The opt-in online "smart brain" is written up in docs/smart-brain-proposal.md (not built; waiting for a yes).

Polish (Phase 4): mini chat and full chat checked on screen (nothing cut off; long words, tables and code wrap or
scroll); scrollbar only shows on hover; suggestion cards at most every 30 min and 10 a day, mostly-dismissed cards
stop, the low-battery card only comes back if the battery drops further; Stop ends research, lessons and plans in
0.2-0.3 s.

New in v1.35 (round 2, owner's list), each tried on this Mac:
- **Exact math engine** (SymPy): equations, systems, quadratics (complex roots too), derivatives, integrals, limits,
  factor/expand/simplify, roots and fractions; "teach me how to solve ..." gives the steps and offers practice.
- **Homework in any app**: TextEdit, Notes, web worksheets in Safari (typed into the answer box) and PDFs/pictures
  (answers saved to a note); the math engine checks every question it can.
- **Flashcards and practice tests** from the screen (cards saved for Quizlet/Anki; the quiz checks each answer).
- **Clarifying questions** with tap-to-answer choices (reminder with no time, text/email with no person, which file,
  what kind of business).
- **Coding help**: small programs (Python checked for mistakes, never run), one-page websites/games/tools opened in
  Safari, explain/fix code on screen.
- **Safari helper**: "build me a website / set up HighLevel / make a logo ..." picks the right online tool, guides or
  does the parts it can (writes the content, types it in); logins, passwords, payments and publishing stay yours.
- **Job applications**: resume saved privately, search of company career sites and LinkedIn, you approve the list,
  then per job a tailored cover letter, the form filled, and "Submit to <Company>?" before pressing Submit (always
  confirmed on screen; never on LinkedIn, which forbids automated applying: you press Submit there).
- **Coupons**: offered on checkout pages; codes found for that store and tried (up to 5) in the coupon box only;
  stops at the first that works (tested with a pretend checkout: wrong codes caught, the right one $80 -> $72).
- Orb peeks from the screen edge when tucked and moves at 60 fps; general questions skip the context block (smarter
  3B answers start in about 0.65 s); "show Roxxe", routines list, shortcuts without a comma, "make a file called ...",
  to-do statements offer reminders, faster briefing, notes from "this page", file recovery without code files.

Honest limits of round 2: guided website lessons depend on the small model reading the page (the content writing is
good; the step-by-step guidance on complex sites is weak). Job sites need you for logins, CAPTCHAs and uploading the
resume file into their upload box; coupon codes are only as good as what the web shows for that store. "Never wrong"
isn't possible on local models: math is exact (engine); facts can still be wrong (the 3B model).

Not checked yet (need a real call, the microphone, a video, or an hour of use): call summaries and dings in a call,
listen & take notes, the video-to-action card, pen homework, the Ctrl+Alt+Esc and Cmd+Shift+Space keys
(they need the installed app's keyboard permission; the test copy run from the folder doesn't have it).
Limits: answers are still from small local models (3B at best): facts can be wrong and research briefs mix things up.
Pages, Numbers, Spotify and GoodNotes aren't installed on this Mac, so they weren't tested.

## v1.33: fortune cookie, call dings, big plans, video to action, homework

Done:
- Morning fortune cookie: once a day before noon a card says "Your fortune cookie is ready", and "open my fortune
  cookie" works any time (same fortune all day, plus lucky numbers).
- Call dings: "ding me when someone says my name / budget / the launch". Roxxe also listens for related words, matches
  plurals and close spellings ("Jaxon" for "Jackson"), plays a ding and shows what was said. It still asks on every
  call; the new "Just ding me" choice only listens for your words and keeps nothing.
- Big goals: "help me start a dropshipping business" (or any project) gets a step-by-step plan that says who does each
  step. On "yes", Roxxe does its steps (research into a spreadsheet, writing in Pages, web searches, reminders) and your
  steps go on your to-do list. It's honest about money: no promises of profit.
- Video to action: after you watch a how-to YouTube video for at least 3 minutes, a card asks "Want me to help you
  actually do it?". Roxxe reads the video's captions and makes the same kind of plan. This works for any topic.
- Homework: "do my homework in Pages" or "... with the pen in GoodNotes". Roxxe reads the questions on screen, shows
  the working, then types the answers, or writes them as real pen strokes where your pointer is. Moving the mouse or
  pressing Stop stops it.

Limits:
- The plan uses the small model on the Mac, so it takes 10 to 30 seconds. Its steps are only as good as that model.
- Homework answers come from the medium model: check them, especially long math.
- Pen writing uses a plain single-line font (it looks neat, not like your own handwriting), and the app must accept
  mouse drawing.
- Call dings (v1.34): the Mac's own live, on-device speech recognition dings about 1 second after the word (it asks
  once for Speech Recognition permission). If that's unavailable it checks 3-second pieces that overlap by 1 second
  (about 2 to 4 seconds). With headphones, Roxxe only hears your side.

## v1.32: smarter, current, and much more helpful on its own

Measured (4-core test box): first word within 1 s for 28/28, complete answer under 2 s for 24/28 (median 1.2 s);
intelligence 30/33; follow-ups 8/10 questions + 7/7 actions; memory 6/6 (instant); commands 90/90.

- **Fixed**: "show me..." could close the app (window positions were read from a background thread; now the main
  thread keeps a copy). If it ever still closes, the reason is in ~/Library/Application Support/Roxxe/crash.log.
- **Orb**: hides fully in the wall after 30 quiet seconds; mouse into the top corner pulls it back out (stretchy
  pop); comes out by itself with a suggestion card beside it.
- **Current information**: questions about things that change (president, scores, prices, latest...) are looked
  up on the web first (several search services, with this year), cached; honest when offline.
- **Full chat** picks up an answer still coming in from the small chat.
- **Listen & take notes** -> Apple Notes. With the lid closed it needs AirPods/an external mic (2018+ MacBooks cut
  the built-in mic in hardware when the lid closes) and power (macOS sleeps on battery with the lid closed).
- **Multi-step requests** run step by step ("find X, then summarize it, and after that make a note").
- **Features 21-40**: clipboard history, forgotten tabs (browser history), smart search (Spotlight with several
  wordings), file recovery (Trash, Time Machine), backup checks, save to brain, connections ("everything about my
  X project"), time report, guides, personality styles, research with sources, app recommendations, task offers,
  noteworthy numbers, Roxxe Home (command center), focus with goals (hides distractions, holds suggestions),
  duplicates, meeting to-dos to Reminders, a local workflow library.
- **313-idea catalog** (companion/ideas.py): help that fits the app, page, time of day and state of the Mac; up to
  about every 20 minutes (Less/Normal/More in the menu bar), learns from what you dismiss.

Still to do / not checked on the real Mac:
- Smart notifications for OTHER apps' notifications aren't possible (macOS doesn't let apps read or hold other
  apps' notifications); Roxxe holds its own suggestions during focus and calls instead.
- Safari history needs Full Disk Access for Roxxe (Chrome/Edge/Brave/Arc work without it).
- Workflow marketplace is a local library: sharing with other people needs an online service.
- The 3B model still says Venus is closest to the sun, and "Monday is two days after which day" is wrong.
- Call/listen notes don't know who said what (no speaker labels).

## v1.31: Click is now Roxxe, and it looks out for you on its own

- **Renamed** everything you see (app, cursor, "Hey Roxxe", Roxxe.app, Roxxe-Intel.dmg, app.roxxe.assistant). The data
  folder moves from ClickCompanion to Roxxe on first start; an old running Click is closed and Roxxe offers to move
  the old app to the Trash. macOS asks for Accessibility / Screen Recording / Microphone again once (new app).
  Internal names (Python packages, CLICK_* settings, the repo) stay: nobody sees them and renaming them risks breaks.
- **Proactive brain** (pc-companion/companion/brain.py, habits.py): battery care (plugged in at 100% for hours),
  tidy Downloads/desktop, quit unused apps when memory is low, big trash on a full disk, start-of-day app habits
  -> a shortcut, flipping between two apps -> "want me to move that for you?", Night Shift late at night done on
  its own (says so; "undo that"). A few offers a day (about one an hour); battery/meeting always get through.
- **New actions**: tidy folders (nothing deleted, undoable), quit unused apps, move a window to the other screen,
  move information between apps (Mail -> spreadsheet, page -> note...), research into a spreadsheet, this Mac's
  details in answers about the computer, skill level per app from finished lessons.
- **First word**: every model and way of thinking reads its instructions at start-up, so first words come in
  0.5-0.8 s after a fresh start on the test box; everyday words like "tonight" no longer pull in web tools.

Still to do / not checked on the real Mac:
- Battery care can't flip the charging switch itself (macOS has no command for it on Intel Macs): it opens the
  setting and points at it. Real 80% charge limits exist only on Apple Silicon.
- Cross-app copying reads what's visible in the window (long lists that need scrolling are only partly read).
- Research prices come from search-result snippets, not the shops' pages.
- Workflow marketplace (#18) still needs an online service; workflows can be exported/imported as files.

## v1.30: smarter brain, computer buddy (measured with tools/evals/bench.py, 4-core test box)

Before -> after: complete answer under 2 s 19/28 -> 22/28 (median 1.4 s, first word 0.3 s); intelligence 23/33 ->
31/33; follow-ups 7/10 -> 8/10 questions + 7/7 actions; memory 2/6 -> 6/6 (instant); commands still 90/90.

What changed: every message is sorted by how much thinking it needs (pi-hub/app/think.py): word problems go through
Roxxe's calculator (the AI only writes the arithmetic), puzzles get a few hidden lines of thinking on the 3B model,
facts use the 3B model (24/24 vs 22/24), everyday answers are short and complete. Invented actions are blocked
(every AI-planned step must match words in the request). Corrections ("no, I meant Safari") undo and redo.
Computer buddy memory (pi-hub/app/buddy.py): prices, sites, files, time machine, "where did I leave off", daily
summaries kept for good. Call summaries (pc-companion/companion/calls.py) and personal shortcuts.

Still to do / not checked on the real Mac:
- **Speed**: the remaining slow answers are 25-30 word explanations (~12 words/s here). Next: faster writing
  (Roxxe Engine on the Radeon, if the "Check everything" report shows it works) - not shorter answers.
- **3B model** downloads in the background on first start (1.9 GB); until then facts/puzzles use the small model.
- **Still wrong sometimes**: "closest planet to the sun" (the 3B model also says Venus with Roxxe's context),
  "Monday is two days after which day", "what else did J.K. Rowling write". Idea: a small fact check for one-line
  facts, or a fine-tuned model (tools/training).
- **Answers from call summaries take 6-8 s** (the 3B model reads the whole summary).
- **Call summaries hear the microphone only**: both sides on speakers, only your side with headphones. Next: the
  other side through ScreenCaptureKit system audio (macOS 13+), which needs testing on the real Mac. Speakers are
  not named in the transcript, so "who will do what" can be wrong.
- **Web addresses**: macOS asks once per browser "Roxxe wants to control Safari" (Automation); if declined, notes
  have the page title but no address.
- **Orb tucking, the buddy question and the call question** were tested off-screen only.
- **Not built (from the 20 ideas)**: automatic workflow discovery from repeated actions (#8, #17), a shared
  automation marketplace (#18, needs an online service), cross-app copy of data between apps (#13, #20),
  "move this window to the other monitor" (#14), predictions offered before you ask (#3, beyond routine ideas).

## Understanding what people say

- **v1.29:** brightness and Night Shift, "shoot sarah a text saying...", "let/tell/ask/ping X...", Spotify
  ("play X on spotify"), timers, focus durations, sleep, bluetooth, Google Docs, "remember to...", undo and
  routines are understood. The understanding bench (`tools/evals/eval_understand.py`, 90 messy requests through
  the real pipeline) passes 40/40, 30/30 held out, and 20/20 on a fresh set (it was 16/20 before tuning).
- **Training the small model** (`tools/training/train_click_planner.ipynb`, free Colab GPU, ~30 min) is ready
  but hasn't been run on the real data yet. It produces `click-planner.gguf` (Roxxe's own converter,
  `engine/click_engine/to_gguf.py`, tested: Ollama and Roxxe Engine both run it), added with menu bar >
  "Use a trained model...". Not yet measured: whether the trained model beats the rules + base model.
- **Collect the user's real misunderstood phrases** and turn each one into a test (and training data).

## Lessons (Roxxe teaching)

- **Never tested on the real Mac yet.** All lesson tests use simulated screens built from real app menus.
  GitHub's Macs can't grant Accessibility / Screen Recording, so real button reading and the "you finished the
  step" detection (window list, typing length) need checking on the user's laptop.
- **Picture-only buttons** (icons with no name or tooltip, e.g. parts of Blender, games) can't be found by
  name. Roxxe points at the area of the window instead. Fix idea: run the vision model on a crop of the window
  only when needed (slow on Intel: ~10-30 s), or match icons against a small icon library.
- **Apps that don't share their menus/buttons with macOS** (Blender, some games, some web/Electron apps) are
  taught step by step from on-screen text (OCR) with the fast model: no plan, so long tasks are less reliable.
- **Held-out accuracy of the step-by-step picker is ~10/12.** Misses: Music "make a playlist" (File > New >
  Playlist is two levels deep) and Photos albums (roundabout route).
- **Plans sometimes add extra steps after the task is done** (e.g. GIMP blur then "Layer to Image Size").
  The prompt says not to; a check that ends the lesson when the goal's command was clicked would be safer.
- **Dialogs** (v1.29): when a planned button isn't on screen because a dialog opened, the lesson re-plans
  once for that window. Not checked on the real Mac yet.
- **Typing steps** (v1.29) wait for 3+ letters and a 4 s pause, so slow typists aren't moved on early.
- **Lesson planning takes ~5-10 s** on the i9 (7B model). Could be faster with our own engine (below) or a
  smaller fine-tuned planner.

## Music

- **Never tested against the real Music app** (AppleScript can't run here). "Check everything" (menu bar)
  now counts the library, so the report shows whether Roxxe can read it.
- **Songs not in the library**: opened in Apple Music; pressing Play for the user is best effort (Accessibility)
  and full songs need an Apple Music subscription.
- **Spotify** (v1.29): "play X on spotify" opens Spotify's search for X and presses Play (best effort through
  Accessibility; exact tracks need Spotify's web API and an account key). Pause/next/volume control whichever
  player is playing. Not checked on the real Mac yet.

## Speed

- **Next speed goal (from the user, to try later):** the first words already come out fast, but the FULL answer
  often doesn't. Work on finishing answers faster too (writing speed, shorter answers when that's enough,
  the graphics chip, guess-ahead writing), not only on the time to the first word.

- **v1.28 speed pass (target: every request starts answering within 2 s).** Measured on a 4-core test machine
  with the real models: typical questions start in ~0.4 s, small talk instantly, commands/lessons show something
  in <0.1 s. Fixed: model reloads (num_ctx changed per request), a 4th model (memory embeddings) pushing the chat
  models out, tool lists offered for words like "paint"/"point", the history window moving every turn, messages
  replayed differently from how they were sent, and the conversation pre-read after each answer.
  Still slower than 2 s to FINISH: screen questions (~3-5 s: reading the screen first), long explanations
  (stream in over a few seconds), Smart mode (5-20 s on Intel, now off by default).
- (v1.29) Failed-action messages are replayed to the AI in a neutral form, so it no longer imitates
  "I couldn't finish that".

- **Smart mode answers are slower to finish** (7B writes ~7-9 words/s on the i9 vs ~25 for the small model).
- **Roxxe Engine (our own, written from scratch) is in beta**: off by default (menu bar > Use Roxxe Engine).
  v1.29, measured on the 4-core test box with the 1.5B model:
  - Roxxe's own 4-bit format (CQ4: a low value and a step per 32 weights, fitted by least squares) for the
    layers: writing 14 -> ~18-20 words/s (Ollama ~22 here), same top word as 8-bit 92% of the time (perplexity
    +5%, similar to the usual 4-bit formats). Converted once at first load (~7 s) and saved next to the model.
  - The thread pool now really sleeps when idle: with two models loaded, writing was 6 words/s, now 18.
  - Speculative decoding (the 0.5B model guesses ahead, the real one checks several words at once), exact for
    every temperature. Slower on the 4-core box (checking 4 words costs 1.8x one word here), so "auto" times
    both ways and uses the faster one on each Mac.
  - **The graphics chip (AMD Radeon) through Metal**: the whole answer step runs on the GPU. It can't be tested
    here (no Mac GPU; GitHub's Macs have none either), so at every load it runs the same words on the processor
    and the GPU and only uses the GPU if the answers match and it's faster. "Check everything" reports what
    happened. Expect fixes after the first report from the real MacBook.
  Still to do: faster prompt reading (~65 vs ~150 tokens/s here; Ollama uses this box's AVX-512, which the
  2018 i9 doesn't have, so the real gap there is smaller), the 7B smart model and pictures in Roxxe Engine,
  Apple Silicon (NEON) math, stopping a read-ahead as soon as a real question arrives.
- Ollama can't use AMD graphics chips on Intel Macs, so with Ollama everything stays on the processor.

## Companion (v1.29)

- **"Hey Roxxe"** (menu bar, off by default): offline wake word with the tiny speech model; checked in CI with
  macOS's own voice. Not tried with the real microphone yet (background noise, accents).
- **Routines**: "every morning at 8 open mail", plus ideas learned from which app is opened first most mornings
  or evenings ("suggest a routine"). They run once a day, up to an hour late if the Mac was asleep.
- **Undo**: "undo that" reverses the last thing Roxxe did (volume, brightness, dark mode, wifi, opened apps,
  music...) and says what can't be undone (sent messages, emptied trash).

## Pictures and video games

- **Teaching video games / understanding pictures** isn't done. Needs a vision model: on Ollama now
  (qwen3-vl 2B, slow on Intel: tens of seconds per screenshot), later in Roxxe Engine. Idea: a "coach" mode that
  looks at a screenshot only when asked or when the screen changes a lot, and points at what it found.

## Other

- Summaries of very long pages use the fast model (the smart one would take ~20 s just to read them).
- The Windows build hasn't been worked on in a long time.

## Test benches (tools/evals)

Need Ollama running locally with `qwen2.5:1.5b` (and `qwen2.5:7b` for Smart mode). Run from the repo root:

| Script | What it measures |
|---|---|
| `python tools/evals/eval_tutor.py` | picking the right button on 11 everyday screens (fast model) |
| `python tools/evals/eval_holdout.py` | same, on 12 tasks it was never tuned on |
| `python tools/evals/e2e_obscure.py qwen2.5:7b` | full lessons in Audacity, GIMP, VLC, Inkscape, OBS, HandBrake |
| `python tools/evals/e2e_lesson.py` (and `SC=safari ...`) | full Blender / Safari lessons |
| `python tools/evals/eval_lang.py qwen2.5:7b` | messy requests the rules don't cover (planner) |
| `python tools/evals/eval_understand.py qwen2.5:1.5b` (`HELD_OUT=1` / `FRESH=1`) | 90 everyday requests, full pipeline |
| `python tools/evals/bench.py all --label NAME` | speed (first word + complete), intelligence, context, memory; saved to results/ |
| `python engine/tests/bench.py MODEL.gguf` / `engine/tests/quality.py MODEL.gguf` | Roxxe Engine speed / 4-bit quality |

Results at v1.26: 11/11, 10/12, 17/17, both full lessons OK, language 16/18 (smart) vs 9/18 (fast).
