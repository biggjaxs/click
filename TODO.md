# Roxxe: what it can't do yet (to fix later)

Written after v1.26 (build-53), updated for v1.35. Each item says what's wrong, what we know, and an idea for the fix.
The test benches in `tools/evals/` (see the bottom) measure most of these with the real AI models.


## Dec 24, later: managers invite people, and Roxxe knows each computer's screen (on the MacBook only, not uploaded yet)

- **Starting.** First screen (setup window and chat): "I run the team" (early access code + company + name) or "I was invited".
  `team.start_early` -> website `/api/invite` action "start", which makes the company and its manager code.
- **Inviting.** Control Center > Invite people (also My Company and the getting-started card): name, Employee or Manager, then a link to
  copy or an email draft. The link is `<site>/join/#CODE`; its button opens Roxxe, which checks the code by itself; the person presses
  Join. Unused invites are listed and can be canceled. Companies from the old codes page type the early access code once.
- Nearby (nearby.py): a new Roxxe on its setup screen shows up by itself for managers on the same Wi-Fi (Invite people and
  the Control Center). The manager types the 4-digit number on that screen and a name, and the person is added with nothing
  to press. Same Wi-Fi only, both need this version, and Windows has to allow Roxxe on the network. Not tried yet between
  two real computers. Adding people to the bill waits until payments are on.
  tools/ci_nearby.py does the same on GitHub's Windows, Linux and Mac computers in every build (its answer is a note there).
- Start over (startover.py, both sides): Settings > Account, for employees and for a manager with nobody on their team. The manager is told (later, if their Roxxe is
  off) and keeps or closes the seat. "Log out" is the old Sign out with a clearer name.
- A manager code made before Dec 22 isn't on the website's list: the first invite asks for the early access code and puts that
  company on it (same code, same team).
- Invited managers join the first manager's team as members who can invite. Rules, training and the Control Center stay on the first
  manager's Roxxe: two Roxxes running one team would clash.
- Joining needs the first manager's Roxxe to be open, on the same Wi-Fi or with Remote employees on.
- **Payments: not connected.** Seats made this way are marked `invited` on the website for monthly billing later.
- **Website:** seat picker and buying form removed. Only on the free preview; roxxe.online still has the old pages. Until it's published,
  Roxxe asks the preview's address when roxxe.online doesn't know invites (`team.PREVIEW`; remove it after publishing).
  The downloads there are still older builds that ask for a seat code: publish the site together with the next four builds.
- **Each computer's own screen** (`computer.py`, `places.py`, `whereis.py`, `pcmap.py`, `atspi.py`): where Start, the trash, Wi-Fi, settings
  pages and browser buttons are on Windows 10/11, six Linux desktops and Mac, for Safari, Chrome, Edge, Firefox and Brave; shortcuts are
  translated per system.
- Not checked: any of the screen work on a real Windows or Linux screen; an invite made with the real early access code; the invite link
  opening Roxxe on Windows and Linux. On Linux with Wayland, apps can't press keys or list windows.

## Dec 24: neat pages and easier sign-in (on the MacBook only, not uploaded yet)

- Side menu in groups (Company, Tools, More); one drop-down style on every page; Memory, Company Brain, Connected apps, AI tools,
  My Company, Permissions, All features and Things to try rebuilt as tidy lists; pages fit narrow windows.
- Seat codes: `roxxe://seat/CODE` (the codes page's "Set up on this computer" button) or a copied code fills the code in.
  The person still presses Sign In. The website button is only in the site folder: NOT published.
- Touch ID on the opening screen (Mac only, Settings > Sign-in). The password always works. Asks for the password again after
  signing out, a password reset, or when the Mac's fingerprints change. It can't be used with the lid closed.
- Connected apps: Google and Microsoft become one "Sign in" button once Roxxe is registered with them
  (`bizconnect.GOOGLE_CLIENT`, `MS_CLIENT_ID`); until then the setup steps stay. Slack and QuickBooks need a private key that
  can't ship inside an app.
- Not checked: a real finger on Touch ID, the roxxe:// link on Windows and Linux, Windows Hello (not built).

## v1.38 (Dec 23): smarter about the company, about you and about apps
- Company rules decide (rulesense.py): "can I cold call?" is answered from the rule itself, however the rule or question is worded,
  including rules in the Company Brain. Partly matching rules get one yes/no check by the AI; the answer is always the rule's own words.
  Rules are written as clear sentences ("no going out to eat during break" -> "No one can go out to eat during break"), and a manager can
  just say one in the chat. Limits: very indirect questions can still slip past; then the rule sits beside the question for the AI.
- Nothing made up about the person (truth.py): requests about them use saved facts and [blanks]; a sentence stating an unknown name, age or
  home town is left out; memories need the person's own words, and older identity memories nobody said are set aside once.
- inapp.py: "open the App Store and search YouTube", "play the first/latest MrBeast video" (the real video; the browser may still need one
  click to start it), "open Notes and search for ..." (Mac), "where is Photo Booth" (Dock, else shown among all the apps).
- Speed, same 8 questions before/after: first word 0.49 s / 0.51 s, 9.1 / 9.2 words a second.

## Waiting for the next build
Tried on the owner's Intel MacBook first; all four versions are built and uploaded together when the owner says so.
- Intel Mac: the Dec 23 setup fixes (Quit and Remove, downloads that carry on, plain reasons). Already in Windows 4, Linux 8 and M-series 89.
- Website: the four downloads and the short download page (on the free preview; the live site waits for Netlify credits, Dec 30).
- Windows and Linux update themselves from Settings > Software Update, like the Mac (updater.py): own file, checksum checked, Windows
  closes and reopens by itself, Linux asks for the password. Replacing the app and its build number are checked in both GitHub builds,
  NOT run yet (needs the next upload). Copies from before this (Windows 4, Linux 8 and older) must be downloaded by hand once more.
- The update check brings its own certificates. Apps built on GitHub looked for them in a folder customers' computers don't have, so
  released Mac copies may say "Couldn't reach the update page": those people may also need to download by hand once.
- Quicker first setup (Dec 23, night): a small AI engine ships inside the Windows and Linux app (`packaging/ci/add_engine.sh`, `aiengine.py`, port 11436;
  computers with an NVIDIA card still get the full one). Only the chat brain (about 1 GB, was about 7 GB in all) downloads before you can chat; the
  rest comes later, and steps aside while someone uses Roxxe.
- Slow computers (under 80 pieces of text a second, measured once at the first start) use one small brain: no 3B model, simpler answers.
- Full chat opens wide enough for the side menu (from 700 px), never under the orb. One set of window buttons, Roxxe's icon, matching title bar.
- Cards: no flicker from the see-through shadow, a new card isn't hidden by the one leaving, one "Thanks".
- Windows and Linux: their own words in all 13 ready-made lessons (`guides_pc.py`), reminders, alarms and timers (`pcreminders.py`; they only go off
  while Roxxe is open, a missed one shows at the next start), pop-ups that don't say "this Mac".
- "My dog is called Biscuit" is known when asked for the dog's name. Stray Chinese letters are taken out of English answers.
- The test suites can't open real apps on the owner's Mac any more (they had been opening Music, not Roxxe).
- Real-use test on GitHub: `packaging/ci/real_use.py` (about 20 everyday requests with the real AI; results and pictures on the branch `try-results`).
  Push to `try/source` to try the source, `try/build-N` to build and test the installers without publishing.
- Not explained: the owner's laptop took 40 s to answer "hi". On GitHub's Windows computer it's under a second, old version too.
- Still Mac only: skipping YouTube ads, text messages, night shift, brightness, moving windows, form filling, reading the calendar.

## Setup fixes from the first real Windows try (Dec 23, night)
- [x] Owner's laptop: setup stopped at "AI engine (Ollama)" because Windows' signature check of the 2 GB file took over 2 minutes. Now the
      file is compared with Ollama's published checksum, downloads carry on after a drop or "Try again", and installing has no time limit.
- [x] "Try again" started one more setup each time it failed. Reasons are in plain words.
- [x] Setup has Quit: "Quit for now" or "Remove Roxxe from this computer" (removal.py). The seat code works again after reinstalling.

## Linux version, first draft (Dec 23, night; branch `feature/linux`; GitHub's Linux computer installs, starts and uninstalls it, no person has tried it)
- [x] `linsys.py` (same names as `winsys.py`, so Windows and Linux share `winskills.py`), `platforms/linux.py` (window list, X11), shortcuts,
      clipboard, dictation, volume, media keys, screenshots, password keyring (`winvault.keyring`), Ollama without an admin password (checksum checked).
- [x] Installer `.deb` (Ubuntu 22.04+, Debian 12+, Mint 21+) and `build-linux.yml` (public pre-release `linux-N`).
- [x] M-series Mac build: branch `feature/apple-silicon`, pre-release `apple-N`; the updater picks the file for each Mac's chip.
      Not on the site until the owner has tried it on the new Mac mini (Christmas).
- Limits: on Wayland, Linux hides other windows from apps: no shortcuts, no screen reading, and dictation hands you the words to paste.
  Clipboard history is off when Linux won't say which app it came from. No password-box check like on Mac and Windows.

## Windows version, first build (Dec 23, night; branch `feature/windows`; GitHub's Windows computer builds, installs and starts it; NOT tried by a person yet)
- [x] Windows skills (`winskills.py`, `winsys.py`): open and close apps, links, files, folders, settings pages, volume, play/pause/skip,
      dark mode, lock, sleep, screenshot, Recycle Bin, notes (a file in Documents/Roxxe), email drafts. Mac skills untouched.
- [x] Dictation, talking, clipboard history and shortcuts (`winkeys.py`): Ctrl+Alt+Space talk, Ctrl+Alt+Esc stop, Ctrl+Shift+Space.
- [x] Safety: links and files never pass through a command line; programs are shown, not opened; keys and sign-ins are in Windows
      Credential Manager (`winvault.py`); the Ollama installer's signature is checked before it runs.
- [x] Words: "this PC", "File Explorer", "Alt" (`winfix.py`), Windows shortcuts when asked. Dates that would have crashed: fixed.
- [x] Installer recipe and GitHub build (`build-windows.yml`): can't publish, so the Mac download and updates can't break.
- [x] Found by the first Windows run: Windows has no word list, so "exit chrome" became "edit chrome". Ours now ships (`config/words.txt.gz`).
- Not on Windows yet: Roxxe's own engine (uses Ollama), video maker, text messages, reminders app, call summaries, playing one exact
  song (opens Spotify's results), self-updating. Windows shows "unknown publisher" until there's a signing certificate.

## Removing someone who left, and the video on the site (Dec 23, night)

- **Control Center > Remove**: "Remove and delete the seat" (code dead, Stripe bill one seat smaller from the next charge, no refund for the month) or "Remove, keep the seat"
  (new code for the next person). The employee's Roxxe finds out at its next check-in (about a minute), wipes the company's facts and asks for a new code. No internet: closed later by itself.
  An employee Roxxe that can't reach the manager's for 7 days asks roxxe.online once a day if its seat is open (site: netlify/functions/seat.mjs).
  Limits: Macs with an older Roxxe must update first; tested with a pretend Stripe only; personal chats stay on that Mac behind the code screen.
- roxxe.online shows the 20-second ad (assets/roxxe-ad.mp4).

## Safety check and "however they say it" (Dec 23, night)

- **Safety** (safeguard.py): fixed answers, not the AI, for harmful requests, someone in crisis and emergencies; a typed password or card number is never
  repeated back; true answers about privacy ("do you sell my data" once got a yes); never claims to be human or to have done something it didn't.
- **Doors closed**: other websites can't talk to Roxxe's hub; the Mac app's port listens on this Mac only; employees (or no seat code) can't turn
  business mode off to skip the seat code; orders hidden in a web page, file or the screen are taken out before the AI reads them (outside.py);
  risky shortcuts always ask; files that run code are shown in Finder, not opened.
- **Many wordings** (plainly.py): about 450 everyday phrases tested, typos and slang included; more ways to say stop. Company questions, quizzes and work schedules
  are made from the saved facts by code, because the small AI told people the refund rule backwards.
- Limits: wordings nobody tried can still be misunderstood; replies to upset customers and long texts need a read before sending; "summarize this page" needs a longer page.
- GitHub builds 77 and 78 failed at the signing check: Homebrew's newer openssl was used instead of macOS's own (fixed in selfsign.py).
- Builds 79-81 also stopped before publishing: Homebrew's SQLCipher needed macOS 15 (now the ready-made package), the real-start check didn't know seat codes, a team test guessed 0.6 s for the team door to open (start() now waits until it's open), and cryptography 49+ / newer zeroconf have no Intel Mac version (the build now uses ready-made packages only, so Intel stays on cryptography 48.x: check for security fixes now and then).

## Password at every opening, payments and the download page (Dec 23, evening)

- **Opening**: the start-up animation plays every time Roxxe opens and turns into the password screen (intro.py): the orb and name
  move up, the password field slides in, the right password plays the ending. The orb, dictation and everything else wait for it.
  Settings > Account > "Ask every time Roxxe opens" turns the password off. "Forgot" opens the chat window's reset (seat code).
- **Payments on roxxe.online** (folder "~/site for roxxe"): Stripe Checkout, founding price $29 manager / $15 employee a month (planned after the beta: $70 / $35), a code per seat, billing
  page (card, invoices, cancel). It follows the Stripe key by itself: no key = invite codes only; test key = pretend cards and an invite
  code needed; live key = anyone can pay. Tested against a pretend Stripe only, not yet with the owner's account.
  Limits: adding seats later means a second purchase; a cancelled company keeps the computers it already set up (codes are checked
  once), only new computers are refused; no email with the codes (the link is saved on the customer in Stripe for resending).
- **Download page** (/download/): offers the newest GitHub build, but never build 76 or older (made before seat codes). It says
  "Coming very soon" until a newer build is published.

## Sign-in, still spotlight and orb, and a quicker Roxxe (Dec 23, later)

- **Email and password** (login.py): asked for after the seat code, "Not now" for a Roxxe that was set up before. Only a scrypt hash is
  kept, on this Mac. Signed out = the hub refuses chats and company data (423), not just a screen on top. Forgotten: the seat code
  sets a new one (there is no reset email). Settings > Account: change it, ask every time Roxxe opens, sign out.
  Limits: one person per Mac user, not an online account; suggestions and dictation aren't switched off while signed out.
- **Spotlight** at the top of the start screen is back (a speed pass on Dec 22 had hidden it). It and the orb never move.
- **Speed**: explanations and stories use the quick model (Settings > Chat > "Slower, more detailed answers" brings back the 9B);
  puzzles, school maths and "think hard" still use the 9B. Checks after an answer (company rules, pictures) stop when a new question
  arrives. The floating orb kept the window redrawing: about 67% of a core while idle, now under 10%.

## Polish before customers: company answers, training quizzes, rule reminders and replies (Dec 23)

- **Company answers** come straight from the company's own words (companyfind.py), instantly and with sources. The small AI
  used to pick or reword facts and got most of the test questions wrong. 80 test questions over four made-up companies: 68 right
  and sure, none confidently wrong; the rest are shown as "I'm not certain" or "I don't know that yet". Prices asked together are added up.
- An item with no saved price is never guessed ("how much is a tesla" also gets this; say "in general" for a general answer).
- **Training** (lessons.py): lessons and quizzes are made from the company's own sentences, not written by the AI, so the marked
  answer is always right. Quizzes made before Dec 23 are made again from their lesson the first time they're opened.
- **Rule reminders** catch "half off" and exact arrival times, and quote the rule word for word. Other rules still rely on the
  AI (about 4-6 s, sometimes up to 20 s), so a subtle one can be missed.
- **Customer replies** never answer something the company hasn't told Roxxe, and never decide whether someone will be charged.
- Voice notes keep every task and its day. Lined-up buttons on Rules, AI tools and Announcements.
- Not checked: a real company with real employees; the "about $X a month" prices on the AI tools page are estimates, not looked up.

## Dictation understands people better (Dec 22, late)

- **Better speech model** (voice.py): dictation and talking to Roxxe use whisper small.en (190 MB, checked by its
  fingerprint) instead of base.en. It downloads by itself the first time you dictate; until then, or if it fails, base
  is used. Calls and "Hey Roxxe" keep base. The engine is told how long the clip is (-ac), which makes small as quick as
  base was; if it starts repeating itself, that piece is done again in full.
- **Longer pieces**: long dictations are cut at a pause after 8 s, not 4.
- **The tidy-up no longer changes meaning** (dictation.py): it used to break "trial period", "a new line of...",
  "very, very", repeated digits, web and email addresses, "if you know, ..." and "never mind that".
- Measured on this Mac, wrong words: long dictations with a poor mic 25.1% -> 12.9%; short ones with a poor mic about
  19.5% -> 13-15%; clear mic about 7% -> 5.6-5.9%. 16-20 real people reading aloud (LibriSpeech, noise added), not
  everyday talk through AirPods.
- Large-v3-turbo was better still (about 10%) but took about 5 s a sentence here: try it on the owner's new Mac.

## Company setup, industry starter kits, business plugins, the Monday report and remote employees (Dec 22, night)

- **Company setup (managers)**: five short steps that open once by themselves for a new manager (also the first item of
  the getting-started checklist): type of business, company details (name, website, company email, phone, address,
  hours: these become Company Brain facts), accounts, the website study, then "Here's Roxxe working for you" with three
  real examples (a customer reply, a sample quote that uses no quote number, a training question). Roxxe never asks
  for passwords: accounts are connected on Google's, Microsoft's or Intuit's own sign-in page. (industries.py,
  pages.js EXTRA_PANELS.setup, /api/setup)
- **Industry starter kits** (12): trades, cleaning, salon, food, retail, agency, real estate, construction, auto,
  fitness, professional services, other. Each adds starter rules (only new ones), a 2-lesson training program (only
  when there's no training yet), deeper Company Brain questions, sample quote lines and example customer questions.
- **Business plugins** (bizconnect.py): Outlook / Microsoft 365 email and calendar (Inbox helper, drafts, Meeting
  times use them), QuickBooks (this month in/out, unpaid invoices), Square (sales today/this week), Shopify (orders,
  unshipped), Google reviews (pick a review in Review replies, Post only after a confirm). Keys only in the Keychain.
- **Monday report** (weekly.py): a start-screen card for the manager each week from Monday 7am: hours and money saved
  last week, what Roxxe helped with, training, rule reminders, and connected sales/QuickBooks numbers. Save as a page
  (Documents > Roxxe > Reports) or copy. Never sent by itself.
- **Remote employees** (teamrelay.py + the website's /api/relay): the manager switches it on in Control Center. An
  employee's Roxxe tries the office Wi-Fi first, then a mailbox on roxxe.online. Everything is locked (AES-256-GCM)
  with a key made from the team code before it leaves a Mac; the site deletes each piece when it's picked up or after
  10 minutes. Remote check-ins are every 5 minutes (not every minute).

Honest limits:
- Microsoft and QuickBooks need an app registration (Client ID) until Roxxe has its own registered apps; the steps are
  in Plugins. QuickBooks' live (production) keys need an https address Intuit approves, so for now it works with
  Intuit's development keys. Google reviews need Google to approve the Business Profile API for the Google project.
  None of these sign-ins were tried with real accounts.
- Remote employees: the mailbox is live on roxxe.online (Dec 22). Checked with a pretend manager and employee through
  the real website (join: about 2 s when busy, up to about 25 s after a quiet spell), not with two real Macs.
- The manager's Roxxe checks the mailbox every 2 s while it's in use, every 20 s when quiet (teamrelay.IDLE_S). Each
  check counts towards Netlify's free monthly limit, so look at the plan before many companies turn this on.
  It only works while the manager's Roxxe is open.

## Dictation, calmer AI helpers, a spacing pass and chat memory (Dec 22, evening)

Done:
- **Dictation** (pc-companion/companion/dictate.py + pi-hub/app/dictation.py): a slim pill at the bottom of the screen
  (it never takes focus from your app). Click, talk (no auto-stop, up to 6 minutes), click again: whisper.cpp turns
  speech into text on this Mac, the hub tidies it (instant rules: fillers, stutters, "comma/period/new paragraph",
  "scratch that"; then the medium model for 8+ words: spelling, grammar, self-corrections, lists; its reply is
  rejected if it answers, adds or drops too much), then it's pasted where the cursor is. The paste is marked
  temporary so the clipboard history skips it, and your clipboard comes back. Company and team names plus your own
  "Words to spell right" go to whisper and to the tidy-up. Settings > Chat > Dictation: button on/off, "Tidy it up"
  or "Exactly what I said", custom words. Stop cancels it. **Shortcut**: Control+Option+Space (or Control+Option+D,
  or off) works even with the bar hidden; Esc cancels. Dictation has its own page in Settings (Settings > Dictation).
  **Any key**: presets (Control+Option+Space, Control+Option+D, Right Option, fn/Globe) or "Choose a key..." (a key
  with Control/Option/Command, a function key, or one Option/Command/Control key on its own; plain letters and
  Command+letter are refused). **Hold to talk** (let go and it's typed); **press twice for hands-free** (a lock shows;
  one more press types it); one quick press alone types nothing and shows a hint. A single modifier key is watched
  with flagsChanged; Option+a letter (typing) cancels quietly. The pill click is hands-free too. Tested: a spoken test sentence -> text in 1.8 s with
  "Tidewell" spelled right; rules and the safety check have tests. **Not yet seen on the Mac**: the AI tidy-up on
  real speech, and the paste into another app (needs the installed app and its Accessibility permission).
- **8 built-in AI tools** (AI tools page, aitools.py, /api/tools/*): customer replies (uses the Company Brain, says
  "I'll check" instead of inventing), review replies (sign-off added by code), quotes (printable page in
  Documents/Roxxe/Quotes), receipt reader (Apple Vision OCR -> Documents/Roxxe/Receipts.csv), file finder (Spotlight),
  voice notes to tasks (rules first, then Reminders), meeting times (Google Calendar or the Calendar app; weekdays 9-5,
  one time per day), inbox helper (Gmail or the Mail app; needs you / good to know / junk, reply drafts only).
  Checked on this Mac: quotes, receipts, tasks, file finder, replies (~7 s), reviews (~4 s). NOT yet: meeting times and
  the inbox wait for macOS to ask once for Calendar and Mail (Automation); adding to Reminders not tried (it would
  create real reminders).
- **Dictation: clicked away from the text box** -> the text is copied and the bar says to press Command+V; apps that
  don't say where the cursor is get it typed and copied ("copied too"). Each step is logged ("dictation: ...").
- **Faster, better dictation** (was up to ~20 s): measured whisper at ~2 s for 18 s of speech and the AI rewrite at
  4.5-10 s (the 3B rewriting every word at ~12 words/s on this Mac). Now: speech is transcribed at each pause while
  you talk (Recorder.pause_at), so after you stop only the last part is left (1.7 s for the 18 s sample); the instant
  rules do almost everything (fillers, stutters, spoken punctuation, names by sound: "Jackson" -> Jaxon, "tide well"
  -> Tidewell, and "$400, no wait, $450" / "Tuesday, sorry, Wednesday"); only the one or two sentences with a
  self-correction (or a dictated list) go to the small 1.5B model, with a short prompt. Clean-up 0-1.8 s measured.
  Each dictation logs its timing in companion.log ("dictation: N words, last part Xs, tidy-up Ys").
- **AI tools page** (side menu, pages.js EXTRA_PANELS.tools): paid AI apps built in. Included: Dictation, Ask your
  documents, Email replies, Posts and ads, Translate; Beta: Call and meeting notes; Coming soon: Fix my writing
  anywhere, How-to guides from clicks, Copy text from the screen, Remove photo backgrounds. Prices are rough
  monthly prices of the apps each replaces (no brand names in the app). "Make your own" builds tools with the existing
  toolkit (/api/kit "make") and lists them with Use/Delete. Next: build the four "Coming soon" tools.
- **AI helpers page**: no glossy coloured balls or rainbow chips. Quiet icon tiles (the helper's colour is a small
  dot), template cards with a one-line description, work templates first; Study Buddy, Homework Checker and Workout
  Coach are hidden when the personal features are switched off. "Competitor Spy" is now "Competitor Watch".
- **Spacing pass** (every page, light and dark, 1200x800 and 900x620; an automatic check for overlaps, clipped text
  and things sticking out found none afterwards): the side menu's bottom (name, Incognito, Pause everything) is
  pinned and only the page list scrolls (Pause everything fell off short windows before); "grow" fills its row
  everywhere, so Edit/Remove links and buttons line up on the right (Rules, Control Center); the Company Brain
  question box fills its card; "1 reminder".
- **Chat memory**: chats live in the database on disk, a page at a time. With 2,003 chats, listing them all and
  opening 300 left the hub's memory unchanged (~105 MB); the window's memory went 3 -> 4 MB after opening 150. Added an
  index so the newest-first list stays quick.

## Roxxe 1.37: seat codes from the website, first steps, answer sources, and a calmer, quicker app (Dec 22, later)

Done:
- **Website seat codes** (folder "site for roxxe"): the site makes the codes, and Roxxe checks each one with the site
  once while setting up (POST https://roxxe.online/api/activate with the code and a random computer id; team.check_seat).
  The secret that makes codes (`ROXXE_SEAT_KEY`) lives only in Netlify, never in the app or on GitHub. A Roxxe that is
  already set up never asks again. Roxxe needs the internet once, at setup. All codes
  from one purchase share 4 letters, so employees join their manager. **Early access** (`ROXXE_EARLY_ACCESS=1`,
  `ROXXE_INVITE_CODE`): no payment, an invite code instead; Stripe stays for later. Tested by calling the functions
  directly (no Netlify tool on this Mac); every code passed Roxxe's own check.
- **Setup window redesigned** (onboarding.py): Apple-style centred pages with icon tiles and "what you get" rows; the
  last page differs for managers and employees.
- **First steps card** on the chat's start screen (team.first_steps, /api/first-steps): managers get "website, rules,
  training, team"; employees get a short first day (say hi, rules, training, ask a question). Steps tick themselves
  off when really done; the card can be hidden.
- **Where answers came from**: the "Sources:" line under company answers becomes chips (website, handbook,
  interview...) with dates, and [1] markers become small numbered dots.
- **Help, Contact, Privacy and Terms pages** (pages.js). Contact saves a file on the Desktop; nothing is sent.
- **Chats page** (paged, 60 at a time) and only 5 recent chats in the side menu.
- **Customizing**: font, spacing, corners, message width, send key, greeting/suggestions, thumbs, side-menu pages,
  answer length/tone/emoji, custom colour. Light/dark now works in the Mac app window; dropdown menus readable.
- **Calm and quick**: removed ~15 always-running decorative animations and blurs (the hover lag), the purple sliver
  beside the selected menu item, and fixed hidden menu items (an old rule showed every item, even manager-only ones).
- **Version, build and macOS** in Settings > General; an "Update ready" card when a new version is out.
- **Waking after a rest**: Roxxe starts loading its brain as soon as you come back to the Mac or start typing, and
  no longer goes straight back to resting.

Not done / limits:
- The website changes aren't published, and the seat key still lives in the app's code (fine while Roxxe checks codes
  offline; a stolen key could make codes). Codes aren't emailed; buyers keep the codes page.
- Only tested on this 2018 Intel Mac. Apple Silicon and a second Mac wait for the owner's new Mac.

## Roxxe 1.36: rules and training, accounts and feedback, updates inside the app, a start-up animation (Dec 22)

What's new:
- **Rules & Training** (sidebar). The owner writes the company's rules, one per line (or says "add a rule: ..." in the
  chat). Every Roxxe on the team follows them, and when someone asks for something that breaks one (for example 25% off
  when the rule says no more than 10%), Roxxe adds a "Company rule" reminder under the answer. Numbers are checked
  plainly; other rules go to the AI only when they share words with the request. "Check my screen against our rules"
  checks a draft that's on screen.
- **Training program**: the owner pastes or adds a document (handbook, checklist). Roxxe turns it into short modules with
  a 2-question quiz each, using only that material (made-up numbers are dropped). Without the AI it still makes a plain
  program from the document's own sections. Employees say "start my training" in the chat; the owner sees who finished
  (counts and scores only).
- **Team workflows** (feature 11): "share <a task Roxxe learned> with the team" (or the Workflows tab) sends a task the
  owner showed Roxxe once to every employee's Roxxe, which saves it so "do it" / "show me how" work there too.
- **Value report** (feature 10, owners): time and money saved, tasks done, answers rated helpful, rule reminders,
  training finished, facts learned, 8 weeks of bars and a per-person table (counts only). Print / save as PDF.
- **Settings redone in the style of Apple's System Settings** (macOS Tahoe): search, your account at the top, coloured
  tiles, grouped rows with notes. Panes: Account, General, Software Update, Appearance, Cursor, Personality, Privacy,
  Roxxe for Business, Your Computer, Feedback & Support.
- **Accounts**: "Sign in to Roxxe" with your seat code, an account card (name, optional email kept on the Mac, seat,
  company, member since), Sign Out (asks for the code again, keeps everything).
- **Feedback**: thumbs up/down under each answer (with "what went wrong?"), ideas and problems in Settings (can go to
  the manager), and "Make Report": a problem report on the Desktop with version, permissions and only Roxxe's own
  warnings/errors (secrets and emails hidden, never chats or typing).
- **Software Update inside the app**: checks the releases page once a day, says when a new version is ready, downloads,
  checks it's really Roxxe, and swaps it in on restart (permissions stay on thanks to the self-signing).
- **Start-up animation** after each install/update: ring, orb, "Roxxe" letter by letter, then it glides to the orb's
  corner. Click to skip; Reduce Motion gets a simple fade.
- **Website study reads only the website**: no more web searches by company name (they found other companies with the
  same name). Sites built with JavaScript are read the way a browser shows them (pagereader.py). Old held "web:" leads
  are retired on the next Research.

Limits (honest):
- In-app updates only find releases on GitHub (`build-N`). Builds installed by hand never see an update older than them.
- Training made by the small model is checked against the material, but the quiz questions can still be plain.
- Rule reminders are a second look after the answer, not a block: the person can still send it.
- The Value report's hours are estimates (minutes per kind of task at the hourly rate set in the Control Center).

## Roxxe for Business: speed, resting when idle, and a much deeper study of the company (Dec 21, later)

Why it was slow (measured on this Mac): three models held about 10 GB all day; the dictation app was mistaken for a call,
so models were unloaded and reloaded; there were two versions of the standing instructions; the algebra engine loaded
for every question; and the Mac itself was slowed down by heat, sometimes to 20% speed (Spotlight indexing and photo
analysis by macOS, not Roxxe).
- **The worst one**: every message looked into Documents/Roxxe/Plugins. After an update macOS holds that until its "Roxxe
  would like to access files in your Documents folder" box is answered, so every question hung. `plugins.current` now
  never waits more than 0.4 s. It only shows in the installed app: always time a question there right after an update.
- **Resting** (pc-companion/companion/rest.py): the Smart model leaves memory after 10 minutes unused, everything after
  30 (10 if nobody is at the Mac). Opening Roxxe or typing wakes it and re-reads the instructions. Background AI work
  never counts as use and never wakes the models. The chat page's endless animations pause when it isn't in front.
- **Answers**: one set of instructions for every lane; a question interrupts any warm-up; under 45% Mac speed there is no
  Smart model and answers are shorter (`quiet.slow`). "I'm doing X" answers at once with buttons.
- **Company study** (pi-hub/app/companystudy.py): the whole website (site map, up to 60 pages, robots.txt respected),
  exact details from schema.org (hours, address, prices, FAQs), company documents (PDF, Word, Excel, CSV, text; owner-only
  unless shared), reviews/news/competitors as leads the owner confirms, a weekly re-check that only re-reads changed
  pages, and close reading by the AI one piece at a time when the Mac is cool, in use and nobody is waiting. Every AI fact
  must be backed by the text it came from (`grounded`). Announcements are remembered too.
- **The talk** asks what the team couldn't get answered first, follows up on very short answers, and after the 31
  questions asks new ones made from what it knows. **How <company> works**: one page made only of facts.

Honest limits: at 20% Mac speed the first word still takes 10-14 s (up to a minute in the first minute after opening), and one page takes the AI about a minute to read, so
a big site takes a day or more of normal use to read closely (the obvious facts are there right away). A site that
only shows its text with JavaScript gives little. Scanned PDFs can't be read. Fine print pages only give their exact
details. The close reading was tried on sample text, not yet on a real owner's site from start to finish.

## Roxxe for Business: the Company Brain, talking to teach, practice and the owner's insights (Dec 21)

- **Company Brain** (pi-hub/app/companybrain.py, new side-menu screen): Roxxe's own memory of how the company runs,
  in 13 sections (the basics, what we sell, customers, team, how things are done, policies, tools, suppliers, how we
  talk, goals, history, money (owner only), great examples). Every fact keeps where it came from (owner talk, website,
  handbook, a team member, the web), when, and how sure Roxxe is. The same fact again counts as a confirmation; two
  facts that disagree are flagged for the owner to pick. Passwords, card numbers and ID numbers are never saved.
- **Talk to teach**: "interview me about my company" asks 31 questions one at a time (skip / stop). On the Mac, press
  the mic and say "let's talk about my company": Roxxe keeps listening after each answer like a phone call until you
  say "end the call". Answers are saved at once, then tidied into clean facts by the AI in the background.
- **Research**: type the website in Company Brain; Roxxe reads the site (see above), plus what web
  search says (marked "a guess" until the owner confirms). **Ideas**: 10 specific ideas from what it knows.
- **Anyone can ask**: "what's our refund policy?" answers only from the Company Brain, with numbered sources. If it
  doesn't know, it says so and the question goes to the owner's "Needs you" list; one answer and everyone knows.
  Employees' Roxxes get a fresh copy over the office Wi-Fi (every 5 minutes, and before a company question).
- **The team teaches Roxxe**: "remember for the company: ...", "teach Roxxe about <topic>" (4 questions), and the owner
  can say "Sam is leaving" / "ask Sam to teach Roxxe about X" to capture know-how as tasks. Owner confirms or removes.
- "show me around" gives a new person a tour; "save that as an example" keeps a great answer as a team example.
- **Practice partner** (teamcoach.py): "practice with an angry customer", "practice a cold call", "practice a hard
  talk with an employee"... Roxxe plays the other person, then "end practice" scores it out of 10 with tips.
- **My record**: "my record" / "write a summary for my review": tasks, time saved, license, practice scores, tools
  built, things taught.
- **Owner insights** (Control Center "What Roxxe noticed") and **"weekly report"** (also a Monday pop-up card):
  time saved, where the time goes, who may need a check-in, training, safety, and what the Company Brain is missing.
  Counts and patterns only, never what anyone typed.

Honest limits: checked with two test copies (owner + employee) on this Mac with the small backup AI, so answers were
quick lists of facts with sources rather than written answers, and the practice partner fell back to simple replies;
the installed app uses the better model. Not checked: talk mode by voice on the Mac (it needs the microphone),
website research on a real website, the Monday card. Not built: watching for repeated work to automate and "stuck"
detection (both would need to watch the screen all day; left out on purpose for privacy).

## Roxxe for Business: Roxxe does much more for each job, builds its own tools, and the owner sees it all (Dec 21)

New in `pi-hub/app/workkit.py` (tests: `pi-hub/tests/test_workkit.py`).
- **Job toolkits.** 9 jobs (new: Tech and IT, Finance and bookkeeping, HR and hiring) with 5-8 tools each, plus 6
  for everyone. Examples: Sales gets Cold-call script, Handle an objection, Follow-up email, Discovery questions; Tech
  gets Explain this code, Fix this error, Write a script. Say "use <tool>" (any job's tool works this way) or a tool's
  exact name. Roxxe asks for what it needs, then the AI does it. "What can you do for me" lists them. Each job also
  adds a short brief to Roxxe's instructions, so normal questions get job-smart answers too.
- **Roxxe builds its own tools.** "Make me a tool that…" (or "build a tool called X that…", or the box in My
  Training) saves a new tool. "Improve <tool> so it…" changes it, and "shorter" right after a tool runs teaches that
  tool too. "Share <tool> with the team" puts it in everyone's toolkit (kept with the Team Hub's shared prompts).
- **Roxxe learns each person.** "From now on…", "always…" or "never…" adds a rule. Asking for the same change 3
  times in 2 weeks (shorter, more formal, friendlier, simpler, no emojis, bullets) adds it by itself, with a note.
  My Training → What Roxxe learned shows and removes them.
- **Owner's Control Center.** Money saved (time × average pay + a cloud AI plan per person, both editable), hours
  saved, tasks this month, trend vs. last week, who's online (employees check in every minute), what kind of work
  each person is doing right now, what the team uses Roxxe for, and safety alerts.
- **Safety alerts.** A card number, Social Security number, password, secret key or bank account number typed into
  Roxxe gives the person a warning and the owner an alert. Harmful requests (phishing, hacking in, fake reviews,
  unfair hiring…) are refused and alerted. The owner sees who, what kind and when, never the words.

Honest limits:
- Counts and minutes saved are estimates by kind of request (an email ≈ 6 min, a document ≈ 12).
- The "kind of work" and safety checks are word patterns, not AI: some requests will land in "Other", and unusual
  harmful wording can slip past.
- Tools Roxxe builds are saved instructions for the AI, not new code, so they can only do what Roxxe can already do.
- Checked in a test copy with no Mac app attached, so answers came from the small backup model (12-21 s to first
  words, weaker writing). Not yet checked with two real Macs over Wi-Fi.
- After a tool runs, the chat history keeps the tool's full instructions as the person's message.

## Roxxe for Business: faster, business-smart answers and a livelier menu (Dec 20)

- **Speed.** The slow answers (5-40 s to the first word) were Roxxe's own doing, not the model (warm, it starts in 0.1 s):
  the 2018 MacBook is hot most of the day (52-79% speed), and a hot Mac used to switch Roxxe to "light mode" (2 of 6
  cores, brains unloaded), so every answer re-read everything 3x slower. Now heat only rests the background extras
  (screen watching, suggestions); answers keep every core. Calls still get full light mode.
- **Work brief.** With a company set up, everyday answers use a short business brief (business.WORK_PROMPT: the company,
  who's asking, finished text ready to copy, [brackets] instead of made-up prices/dates/refunds, an example email). It
  never changes, so it's read once and remembered: first words in about 1 s after that.
- **Work tasks** (think.is_work): business writing and advice get the work brief, room for a whole email (320), the
  mid-size model, and a topic note next to the question (business.work_note: no rewards for reviews, no made-up
  prices, fair hiring, no promised refunds). "make it friendlier/shorter" right after one changes that piece.
- Checked on this Mac: order-delay email, thank-you note, job post, Google reviews (now within Google's rules), pricing.
- Limits: the 3B model still sometimes adds a small promise ("shipped immediately") to complaint replies; the first
  answer after starting Roxxe takes 10-30 s while it reads the brief once (hot Mac); "write an email to X that..."
  still opens a Mail draft (the existing feature), while "write a short email..." answers in the chat.
- Menu: a highlight that glides to the page you open, a hover pill that follows the mouse, icons that wake up, the menu
  building itself in, a living brand orb, New chat shine, and the home orb lighting up while you type.

## Roxxe for Business: a Roxxe course, owner controls and a smoother app (Dec 20, later)

- **AI License rebuilt around Roxxe.** The 6 lessons now teach how to use *Roxxe* safely and to help people: meet Roxxe
  (what stays on this computer, what the manager sees), ask like a pro (C.A.R.), Roxxe drafts / you decide (emails stay
  drafts until "Send it"), keep it safe, help customers and teammates (handbook answers, pointing, #help, Team prompts),
  the daily habit. The 10 test questions are about Roxxe too. Answers are **tap buttons**; every check is instant
  (simple rules, no AI model), so each step answers in under 0.1 s (it used to wait 6-40 s for the model).
- **Practical test done with Roxxe:** they ask Roxxe to write the reply to the review, steer it, then tap "Grade my
  reply" (or paste "Final: ..."). Graded instantly on the 12-point rubric; [blanks] left in cost a point with a tip.
- **Glitches fixed:** the menu opened *behind* an open screen in the chat window (now always on top); switching
  screens quickly let a slow screen draw over the new one (each screen now draws into its own box); refreshing a
  screen no longer flashes "Loading" (it swaps in place); old refresh timers stopped piling up; the Recent chats list
  no longer squashes into overlapping lines; home bubbles hide once a chat starts; a loading shimmer and a soft
  slide-in for screens.
- **Owner controls:** Control Center people cards (photo-style initials, online dot, lesson progress, scores, expiry,
  "used Roxxe N times this week": the number only, never what was asked), Message / Remind / Remove on each person,
  Announce / Give a task / Remind everyone buttons, and **Company AI rules** that every Roxxe on the team follows.
  Owners can remove channels they added.
- **Chats between people:** unread counts on each direct message and channel, the Team badge counts direct messages
  (and #help for the owner), "Message my manager" and "Ask the team (#help)" in My Training.
- Limits: the usage count needs the employee's Roxxe to report (it does every few minutes on the office Wi-Fi).
  The old AI-model grading is gone, so a request that has all three C.A.R. parts in unusual words may be marked as
  missing one.

## Team Hub: every Roxxe in a company connected (Dec 20, branch feature/ai-license, not in a release yet)

- **Team** in the side menu (owner and joined employees): channels (#general, #help, #wins, owner adds more),
  private messages, announcements with read receipts (owner sees who hasn't read), polls, shout-outs, tasks and
  training the owner assigns (with who's done), "Nudge everyone who isn't licensed" (a training task and a friendly
  message), shared team prompts (star, pin, "Use it"), and the company handbook.
- Pop-up cards on the Mac for new announcements, tasks, messages to you, polls and #help questions (owner).
  An unread count shows on Team.
- Chat: "tell everyone ..." (Roxxe writes it up, "post it" sends it), "what did I miss", "show my team tasks",
  "show team announcements", and questions about the company ("what's our refund policy?") answered from the
  handbook (the page itself is quoted if the AI model isn't available).
- **Owner's phone**: Team > Your phone makes a 6-digit code; the phone opens http://<owner's computer>:47400/phone on
  the office Wi-Fi: team status, nudge, announcements with read counts, #general chat. Office Wi-Fi only.
- Everything lives on the owner's Roxxe and travels only over the office Wi-Fi (hub.py, phone.py, team.py door).
- Checked live with two separate test copies (owner and employee talking over the network) and the phone page in
  a phone-sized window; 987 hub + 158 Mac tests pass. **Not checked**: the pop-up cards on a real second Mac, and
  the AI-written announcement / handbook answer inside the installed app (the test copies had no AI model).
- Not built yet from the brainstorm: shift handoff notes, practice mode, Level 2 lessons by job, leaderboard and
  challenges, time-saved counter, weekly owner report, screen-pointing help from a teammate, multiple locations,
  a phone app that works away from the office, a founder channel to all companies.

## Roxxe for Business: built for owners and employees (Dec 20, branch feature/ai-license, not in a release yet)

- **Owner ("My Company")**: a checklist to AI-Certified Business: set up,
  their own license, invite the team, everyone licensed. Then "Get your certificate" (company certificate in
  Documents/Roxxe, numbered RXB-...). Certification drops when a license lapses or a new person joins.
- **Kickoff call**: removed Dec 22 at the owner's request (step, booking button, call code and tools/call_code.py).
- **Employee ("My Training")**: the license first, then an AI toolkit of ready-made requests for their job (sales,
  admin, customer service, marketing, operations, owner).
- **Chat welcome screen**: "<Company>'s private AI. Nothing leaves this computer.", buttons for the person (start or
  continue the license, or the owner's company page) plus requests for their job.
- Wide pages now sit beside the side menu instead of under it.
- Checked live on this Mac (owner and employee views, wrong and right call codes); 977 hub tests pass.

## Roxxe for Business, Phase 1 (Dec 20, branch feature/ai-license, not in a release yet)

The plan is docs/ROXXE_FOR_BUSINESS.md (owner approved). Built:
- **Business mode** (pi-hub/app/business.py), on by default: personal features are hidden, never deleted, and each
  comes back in Settings > Roxxe for Business (or "turn on the music feature"). Hidden: music, homework, coupons and
  prices, job applications, fortune cookie, image making, YouTuber finder, clipboard and browser history. A request
  for one gets a short "turned off" answer; the Mac app stops suggesting them (hidden_patterns in the settings).
  Business mode itself can be turned off there. Old tests run with it off (tests/conftest.py).
- **Company setup** (pi-hub/app/team.py): owner gets a join code; employees type it, their name and role. The
  course then skips the name question.
- **Academy** screen: license status and progress, Start/Continue/Renew, join code (owner), connection (employee),
  license file download. Opens by itself the first time.
- **Control Center** (owner only): everyone's status, scores, expiry, last seen; remove someone; add a license file.
- **Office Wi-Fi link**: the owner's Roxxe opens a small team door on port 47400 (join + training results only) and
  announces it (mDNS); employees find it by the join code, or type the address. Licenses are signed (HMAC) with a
  per-person key; edited license files are refused. Wrong codes are slowed down (10 per 10 minutes).
- **Renewal reminders**: a card once a day from 30 days before expiry.
- Checked live on this Mac: setup in the chat window, two test employees joined over the real Wi-Fi (found by
  themselves) and showed up in the Control Center; hidden features answered in under 0.6 s; course greets by name.
  Not checked: two real Macs on the same Wi-Fi, the macOS firewall prompt on the owner's Mac ("accept incoming
  connections?"), the mini chat tile. Known: the side menu covers the left edge of wide screens (was already so).
- Next (Phase 2): company knowledge folder, Level 2 lessons by role, shared prompt library.

## AI License course (Dec 20, branch feature/ai-license, not in a release yet)

"start my AI license": driver's-ed for AI (pi-hub/app/ailicense.py). 6 short lessons with drills Roxxe checks (facts,
safety rules, the C.A.R. prompt formula, steering, everyday tasks, a prompt library saved to Documents/Roxxe), a
10-question test (8 to pass), a practical task (reply to a bad review, 12-point rubric, 8 to pass), then a license card
(HTML, printable) in Documents/Roxxe that expires after 365 days. "pause" / "continue my AI license", "repeat", "skip",
"my AI license", "renew my AI license". Progress lives in the encrypted settings (`ai_license`). Tests:
pi-hub/tests/test_ai_license.py.

- Checked live on this Mac (source run, tools/live/ask.py): all 6 lessons, the test, the practical (graded in about 12 s)
  and the license card in Safari; then pause, status and "reset my AI license" (asks first). Found and fixed live: the
  small model gave a weak prompt full C.A.R. marks, so now it can only add a part the plain check missed, in prompts
  of 12+ words, with "Checking your prompt" showing while it works. Not checked: the mini chat tile and voice.
- Not built yet: the business side (an owner dashboard of who's licensed, several employees on one Roxxe), Level 2,
  and an AI License panel in the chat window. The C.A.R. and practical grading uses the small model plus simple rules,
  so it can be generous.

## Misread requests fixed (Dec 12, not in a release yet)

- "email Mr Lee that I will be late and send it": the right person, your exact words in a tidy draft, no AI and no
  made-up excuses. "And send it" isn't a separate job any more; you still see the email first and press Send.
- "write a short note in Notes about my dog": writes the note instead of saving the request.
- "a web page with a button that counts clicks": codes the page (it made a business site, then suggested Wix).
  "A website for my bakery" still makes a business site.
- A page whose code points at a missing .js file is no longer called "Checked".
- Little pages get short instructions (coding.TINY_WEB_PROMPT): about 25 s instead of 75 s, and no extra parts. A number
  the code changes but marked "const" (the button did nothing) is repaired before saving.
- Checked in the full app on this Mac (source run, small brains): the Mail draft, the note, and 4 little pages opened in
  Safari; both counters and a coin flip were clicked and work. Still weak: a countdown timer only counts 100 seconds
  with no way to choose the time, bigger pages can still have mistakes, and notes may add small made-up details.

## Light during calls and on a hot Mac (Dec 14, not in a release yet)

The owner's Mac crashed during a Zoom call with Roxxe open. No crash report was found, so the cause isn't proven. What was found:
the Mac overheats ("Dark Wake Thermal Emergency" many times since Dec 7, processor held at 20% speed even when almost nothing
runs) and its battery says "Service Recommended" (about 67% of new). Roxxe added to it and had no call mode.

- **Light mode** (pc-companion/companion/callmode.py, calls.py `_stay_light`): on while another app uses the microphone, a call
  window is open, or macOS holds the processor under 70% speed. Only the 1.5B and 3B on 2 threads, one at a time; big brains
  leave memory; no screen notes, suggestions, news sorting or guessing while typing (pi-hub/app/quiet.py). Off 20 s after a
  call, 5 minutes after heat. Homework and explanations are weaker while it's on.
- **Always**: the hub no longer searches the network for a computer it already knows (zeroconf spun nonstop); the orb draws 30
  times a second when it only floats (was 100); the 9B is skipped when under 9 GB of memory is free; call listening uses 2 cores, not 6.
- Measured with a pretend call on the hot Mac (tools/live/call_check.py): Roxxe at rest 76-115% of a core -> 14-20%; all 4
  questions answered (10 s to 3 min); swap didn't grow.
- NOT checked: real Zoom (not installed here), and the switch-on by microphone with a real app (heat had already switched
  it on in the pretend call). During a real call: `tools/live/call_check.py 2 --real` (it also asks Roxxe a few questions).

## Homework on web pages, box by box (Dec 14, not in a release yet)

The owner's school uses Canvas. This is for pages in a web browser; PDFs and documents keep their own ways (below).

- **Every answer box gets its own whole question** (pc-companion/companion/spots.py): blanks inside sentences, "x = [ ]",
  side-by-side columns, tables (row + heading), rich text boxes, drop-downs. Before, pages with only text boxes went by
  numbered lines and where they sat on the page ("x =" was the whole question).
- **Right answers**: the homework brain is now Qwen3.5 4B (40 short questions: 37-39 right, the 3B 27). The 9B answers too
  and, when they differ, works it out step by step (they never missed the same one); Roxxe says which numbers it wasn't
  sure about. About 10-25 s a question. Algebra goes to the calculator first.
- **"Do my homework" types the answers in without asking; "help me with..." shows them first**, then "fill them in".
  Never over what the student wrote, never presses Submit. If another window gets in the way it goes back to the homework
  once they stop typing, or stops and keeps the answers for "fill them in".
- **Notices homework** (brain.py `_homework`): a card when a browser page has 2+ questions with empty boxes.
- **Only in web browsers.** On Dec 14 a test ran while the Claude app's settings were in front, and Roxxe took them for a quiz
  and tried to answer them. Now: browsers only, pages must be mostly real questions, and every key press first checks the
  right app is in front (tests/test_spots.py).
- Test for real: tools/live/homework_check.py "do my homework" tools/live/homework_samples/*.html (waits until the Mac is
  idle, then marks the answers); homework_look.py shows what Roxxe reads without typing.
- NOT checked: the owner's real Canvas pages, Google Docs, Google Forms itself, Chrome.

## Four ideas to make it smarter, all on the Mac (Dec 13, not in a release yet)

- **"Think hard: ..."** (or "think harder" about the last question): the smart brain works step by step and checks itself.
  3 of 3 very hard maths questions it got wrong when quick; about 2 minutes each. Its built-in thinking mode isn't used: 0 of
  3, still not finished after 11 minutes.
- **School maths, science and logic** go to the smart brain when Smart mode is on (12 questions: 11 right, the 3B 2).
  Everyday word problems stay on the calculator way. Trying them on the 9B: 8 of 8, but about 15 s each.
- **Learns from corrections**: "that's wrong, it's 1969" is saved as a memory and used in every chat. Delete the memory and
  it's forgotten.
- **Tries out web pages it writes** (pagecheck.py: opened out of sight, no internet, every button pressed). A short page
  with a problem is rewritten once by Qwen3.5 4B and kept only if it works better: it fixed 2 of 6 broken pages (both short,
  3-5 minutes each). Long pages aren't rewritten; Roxxe says what's wrong. It can't tell if sums or wording are right.
- **Wikipedia saved on the Mac: NOT built.** With the right article to read, the 3B got 20 of 20 facts (18 without; 5 s
  instead of 1 s). Small test. Needs a download of 1-53 GB: ask the owner first.
- Checked live on this Mac: dice maths (32 s), think hard (2 min), a correction in a new chat, a tip calculator that came
  out broken and was fixed (about 2 min), Stop during think hard (0.3 s). NOT checked: the page test inside a built
  Roxxe.app.
- Tests and results: tools/evals/brain-tests/ (think_hard.py, wiki_test.py, page_fix.py).

## Smarter brain for hard questions (Dec 13, not in a release yet)

- Menu bar > "Smart mode" now uses Qwen3.5 9B on Macs with 32 GB (the 7B before; 16 GB Macs keep that). It's switched on
  on the owner's Mac. It does explanations, stories/writing and puzzles. Off = the quick models, as before.
- Still on the quick models: facts, commands, maths (the 9B ignored the calculator's answer format: 2/8, the 3B 7/8),
  lesson plans, emails, questions about the person or their screen. Homework explanations stay on Qwen3.5 4B (the 9B's
  were about as good and took twice as long).
- Measured on this Mac: 16 puzzles, 16 right (the 3B: 11). Explanations start in 6-11 s and finish in 20-30 s (were
  4-6 s and 8-11 s). A 300-word story takes about 2 minutes (was 49 s). Puzzles take 12-23 s.
- It re-reads its instructions every time, so they must stay short (think.SMART_SYSTEM).
- More puzzles are recognised as puzzles (think._PUZZLE). The Mac-keys note no longer leaks into facts ("Canberra, found
  by pressing Control+Cmd+F").
- NOT checked: the Smart mode menu item clicked by hand; answers while Roxxe is also looking at a picture (a fourth model
  in memory can make the next hard question start slower).

## Big brain switch (Dec 12, not in a release yet)

- Menu bar > "Use the big brain": Holo4 35B does every job (chat, plans, code, seeing) instead of the small models. Off by
  default; about 22 GB of memory; must already be downloaded. Off or missing = exactly as before. Try it for one run:
  `ROXXE_BIG_BRAIN=1 tools/live/run-source.sh`.
- Checked on this Mac with tools/evals/harness.py (real hub and brain code, pretend Mac actions). NOT checked: the whole
  app with it on, the menu switch by hand, an M-series Mac.
- Known limit: the fixed rules answer most requests before any brain sees them, so it doesn't help there yet.
- The model comparison tests and results are in tools/evals/brain-tests/.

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

## Selling Roxxe in seats (Dec 21, evening)
- The website ("site for roxxe" folder, Netlify) sells seats: managers $70/month (1-5), employees $35/month. Payment on
  Stripe's own page (monthly). Right after paying, the buyer lands on /codes with one code per seat (RXM-... manager,
  RXE-... employee), can copy/print them, and can "Move" a code to another computer. Server pieces:
  netlify/functions (checkout, codes, activate, release); codes are kept in Netlify Blobs.
- Roxxe asks for the code first (Mac setup window and the chat window); nothing else works until then. It checks the
  code with the website once (only the code and a random computer id are sent), then never again. The code decides
  manager or employee; all codes from one purchase join the same company (the employee finds the manager's Roxxe on the
  office Wi-Fi as before). Managers don't take the AI License course. Payments and billing live only on the website.
- New first-run setup: welcome, seat code, permissions, download, done; smooth fade/slide, a progress bar; the cursor
  demo that highlighted random spots is gone.
- Honest limits: not live yet (needs the Stripe secret key added in Netlify, the site deployed, and Roxxe pointed at the
  site's real address: team.STORE_URL). Codes aren't emailed (the codes page is the place; Stripe emails receipts).
  Changing the number of seats after buying isn't built. Several managers in one company each run their own team door;
  employees join whichever one they find first. Tested locally with pretend payments, not with Stripe test mode.
