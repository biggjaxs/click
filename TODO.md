# Click: what it can't do yet (to fix later)

Written after v1.26 (build-53), updated for v1.29. Each item says what's wrong, what we know, and an idea for the fix.
The test benches in `tools/evals/` (see the bottom) measure most of these with the real AI models.

## Understanding what people say

- **v1.29:** brightness and Night Shift, "shoot sarah a text saying...", "let/tell/ask/ping X...", Spotify
  ("play X on spotify"), timers, focus durations, sleep, bluetooth, Google Docs, "remember to...", undo and
  routines are understood. The understanding bench (`tools/evals/eval_understand.py`, 90 messy requests through
  the real pipeline) passes 40/40, 30/30 held out, and 20/20 on a fresh set (it was 16/20 before tuning).
- **Training the small model** (`tools/training/train_click_planner.ipynb`, free Colab GPU, ~30 min) is ready
  but hasn't been run on the real data yet. It produces `click-planner.gguf` (Click's own converter,
  `engine/click_engine/to_gguf.py`, tested: Ollama and Click Engine both run it), added with menu bar >
  "Use a trained model...". Not yet measured: whether the trained model beats the rules + base model.
- **Collect the user's real misunderstood phrases** and turn each one into a test (and training data).

## Lessons (Clicky teaching)

- **Never tested on the real Mac yet.** All lesson tests use simulated screens built from real app menus.
  GitHub's Macs can't grant Accessibility / Screen Recording, so real button reading and the "you finished the
  step" detection (window list, typing length) need checking on the user's laptop.
- **Picture-only buttons** (icons with no name or tooltip, e.g. parts of Blender, games) can't be found by
  name. Clicky points at the area of the window instead. Fix idea: run the vision model on a crop of the window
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
  now counts the library, so the report shows whether Click can read it.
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
- **Click Engine (our own, written from scratch) is in beta**: off by default (menu bar > Use Click Engine).
  v1.29, measured on the 4-core test box with the 1.5B model:
  - Click's own 4-bit format (CQ4: a low value and a step per 32 weights, fitted by least squares) for the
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
  2018 i9 doesn't have, so the real gap there is smaller), the 7B smart model and pictures in Click Engine,
  Apple Silicon (NEON) math, stopping a read-ahead as soon as a real question arrives.
- Ollama can't use AMD graphics chips on Intel Macs, so with Ollama everything stays on the processor.

## Companion (v1.29)

- **"Hey Clicky"** (menu bar, off by default): offline wake word with the tiny speech model; checked in CI with
  macOS's own voice. Not tried with the real microphone yet (background noise, accents).
- **Routines**: "every morning at 8 open mail", plus ideas learned from which app is opened first most mornings
  or evenings ("suggest a routine"). They run once a day, up to an hour late if the Mac was asleep.
- **Undo**: "undo that" reverses the last thing Click did (volume, brightness, dark mode, wifi, opened apps,
  music...) and says what can't be undone (sent messages, emptied trash).

## Pictures and video games

- **Teaching video games / understanding pictures** isn't done. Needs a vision model: on Ollama now
  (qwen3-vl 2B, slow on Intel: tens of seconds per screenshot), later in Click Engine. Idea: a "coach" mode that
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
| `python engine/tests/bench.py MODEL.gguf` / `engine/tests/quality.py MODEL.gguf` | Click Engine speed / 4-bit quality |

Results at v1.26: 11/11, 10/12, 17/17, both full lessons OK, language 16/18 (smart) vs 9/18 (fast).
