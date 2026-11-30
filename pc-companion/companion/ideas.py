"""Roxxe's idea catalog: 300+ ways it can offer help on its own, each with WHEN it applies and WHAT it would do.

Each idea is checked against what Roxxe can see (never what you type): the app and window title in front, how long
you've been on it, how long you've been working, the time and day, battery, free space, clutter, open apps, how long
since the Mac restarted, and whether this is a new app for you. The brain (brain.py) picks the most useful match,
paces them, and learns: ideas you dismiss come less and then stop; ideas you use come more readily.

    Idea(id, say, button, request, ...when...)
    request = what Roxxe is asked to do when you press the button (any normal Roxxe request)
"""
from __future__ import annotations

import re
import time
from dataclasses import dataclass, field


@dataclass
class Idea:
    id: str
    say: str
    label: str
    request: str
    app: str = ""            # regex on the app in front
    title: str = ""          # regex on the window title
    dwell: float = 0         # minutes on this app/window
    active: float = 0        # minutes of continuous computer use
    hours: tuple = ()        # (from, to) hour of day, e.g. (6, 11)
    days: tuple = ()         # weekdays 0=Mon..6=Sun
    cool_h: float = 24       # at most once per this many hours
    need: dict = field(default_factory=dict)  # numeric checks on signals: {"battery_lt": 20, "disk_lt": 15, ...}
    info: bool = False       # just information (no action button)

    def matches(self, c: dict) -> bool:
        if self.app and not re.search(self.app, c.get("app", ""), re.I):
            return False
        if self.title and not re.search(self.title, c.get("title", ""), re.I):
            return False
        if c.get("dwell", 0) < self.dwell or c.get("active", 0) < self.active:
            return False
        if self.hours:
            a, b = self.hours
            h = c.get("hour", 12)
            if not (a <= h < b if a < b else (h >= a or h < b)):
                return False
        if self.days and c.get("weekday") not in self.days:
            return False
        for key, val in self.need.items():
            name, op = key.rsplit("_", 1)
            have = c.get(name)
            if have is None:
                return False
            if op == "lt" and not have < val or op == "gt" and not have > val or op == "is" and have != val:
                return False
        return True


IDEAS: list[Idea] = []


def _add(*ideas: Idea) -> None:
    IDEAS.extend(ideas)


# ---- 1. help inside the apps people use (what Roxxe could do right there) -------------------------------------------
APP_HELP = [
    # (app regex, short name, [(idea text, button, request, dwell minutes), ...])
    (r"excel|numbers", "the spreadsheet", [
        ("Stuck on a formula? Point at the cell and ask me what it does, or what to type.", "Explain this sheet",
         "explain what's in the spreadsheet on my screen", 15),
        ("Want me to turn this sheet into a chart or a clean summary?", "Summarize the sheet",
         "summarize the spreadsheet on my screen in a few bullet points", 25),
        ("Typing the same kind of thing row after row? I can fill in or tidy data for you.", "Help me with this",
         "what's the fastest way to fill or clean up the data in this spreadsheet", 35)]),
    (r"\bword\b|pages|textedit|google docs", "the document", [
        ("Want me to check this for spelling, grammar and clarity?", "Check my writing",
         "check the writing in the document on my screen and suggest fixes", 20),
        ("Need a summary or a title for what you've written?", "Summarize it", "summarize the document on my screen", 30),
        ("Want to save this as a PDF to send?", "Show me how", "show me how to save this document as a pdf", 40)]),
    (r"powerpoint|keynote|google slides", "the slides", [
        ("Want feedback on these slides (too much text, missing points)?", "Review my slides",
         "review the slides on my screen and suggest improvements", 15),
        ("Want speaker notes or a practice run for this presentation?", "Write speaker notes",
         "write short speaker notes for the slide on my screen", 25)]),
    (r"^mail$|outlook|gmail|spark|airmail", "email", [
        ("Lots of email? I can summarize what's important and what needs a reply.", "Summarize my inbox",
         "summarize the emails on my screen and tell me which need a reply", 10),
        ("Want help writing this reply? Tell me the gist and I'll draft it.", "Draft a reply",
         "help me write a reply to the email on my screen", 6)]),
    (r"messages|whatsapp|telegram|signal|messenger", "messages", [
        ("Need a quick, kind way to say something? I can suggest a reply.", "Suggest a reply",
         "suggest a friendly reply to the message on my screen", 8)]),
    (r"slack|teams|discord", "chat", [
        ("Catching up on a busy channel? I can summarize what you missed.", "Catch me up",
         "summarize the conversation on my screen", 8)]),
    (r"calendar|fantastical|busycal", "your calendar", [
        ("Want me to look at your week and spot free time or clashes?", "Plan my week",
         "look at my calendar on screen and tell me where i have free time this week", 4)]),
    (r"reminders|things|todoist|omnifocus|notion", "your to-dos", [
        ("Want me to sort these to-dos by what's most urgent?", "Prioritize",
         "help me prioritize the tasks on my screen", 6)]),
    (r"notes|obsidian|bear|evernote|onenote", "your notes", [
        ("Want these notes tidied into headings and bullet points?", "Tidy my notes",
         "turn the notes on my screen into a tidy outline", 15),
        ("Studying? I can make flashcards or a quiz from these notes.", "Quiz me", "quiz me on the notes on my screen", 20)]),
    (r"photos|lightroom|preview", "photos", [
        ("Want help organizing these photos into an album?", "Show me how", "show me how to make an album in photos", 10),
        ("Need to make an image smaller to email it? I can show you the quickest way.", "Show me how",
         "show me how to make a photo smaller in preview", 15)]),
    (r"photoshop|gimp|affinity|pixelmator|krita|canva|figma|illustrator|inkscape", "design work", [
        ("Want a tip for what you're trying to do here? Ask me and I'll point at the right tool.", "Teach me",
         "what's a quick tip for what i'm doing in this app", 15),
        ("Been at this a while: want me to remind you to save and export a copy?", "Remind me in 20 min",
         "remind me to save and export a copy in 20 minutes", 45)]),
    (r"final cut|imovie|premiere|davinci|resolve|capcut", "video editing", [
        ("Want me to walk you through exporting this video for YouTube or a phone?", "Teach me",
         "show me how to export a video in this app", 20),
        ("Editing for a while: remember to save a backup of the project. Remind you?", "Remind me",
         "remind me to back up my video project in 30 minutes", 60)]),
    (r"garageband|logic|audacity", "audio", [
        ("Want a quick lesson on cutting, fading or exporting this audio?", "Teach me",
         "teach me how to export audio in this app", 15)]),
    (r"blender|unity|unreal|godot|sketchup|fusion|tinkercad", "3D work", [
        ("Lost in all these buttons? Ask me where something is and I'll point at it.", "Teach me",
         "give me a quick tour of this app", 10)]),
    (r"xcode|visual studio|code|pycharm|intellij|sublime|cursor|terminal|iterm", "coding", [
        ("Seeing an error? Ask me and I'll explain it in plain English.", "Explain the error",
         "explain the error on my screen", 10),
        ("Want me to write a short summary of what you changed today?", "Summarize my work",
         "write a short summary of what i worked on today", 120)]),
    (r"system settings|system preferences", "settings", [
        ("Looking for a setting? Tell me what you want to change and I'll point right at it.", "Find a setting",
         "where is the setting i'm looking for", 2)]),
    (r"app store", "the App Store", [
        ("Looking for an app? Tell me what you want to do and I'll suggest one (free ones first).", "Suggest an app",
         "what app should i use", 3)]),
    (r"finder", "files", [
        ("Looking for a file? Describe it (even roughly) and I'll find it.", "Find a file",
         "find the file i'm looking for", 4)]),
    (r"zoom|facetime|webex|teams", "calls", [
        ("Want me to take notes for this meeting? (Make sure everyone's OK with it.)", "Take notes",
         "listen and take notes on this meeting", 1)]),
    (r"spotify|music", "music", [
        ("Want a playlist for what you're doing (focus, workout, relaxing)?", "Play something",
         "play some music for focusing", 20)]),
    (r"maps", "maps", [
        ("Planning a trip? I can save the directions to Notes or add the time to your calendar.", "Save directions",
         "make a note of the directions on my screen", 5)]),
    (r"preview|acrobat|pdf expert|skim", "a PDF", [
        ("Want a summary of this PDF?", "Summarize it", "summarize the pdf on my screen", 5),
        ("Need to fill in or sign this PDF? I can show you how.", "Show me how", "show me how to sign a pdf in preview", 8)]),
    (r"chess|steam|minecraft|roblox|epic games|league", "a game", [
        ("Want a tip for this game? Ask me what you're stuck on.", "Give me a tip", "give me a tip for the game on my screen", 20)]),
]
for n, (app_re, short, rows) in enumerate(APP_HELP):
    for i, (say, label, request, dwell) in enumerate(rows):
        _add(Idea(f"app-{n}-{short.split()[-1]}-{i}", say, label, request, app=app_re, dwell=dwell, cool_h=24 * 3))

# ---- 2. what's on the page (from the window title) -----------------------------------------------------------------------
PAGES = [
    # (title regex, id, say, button, request)
    (r"invoice", "invoice", "This looks like an invoice. Want me to save the amount and due date to Notes?", "Save it",
     "make a note of the invoice amount and due date on my screen"),
    (r"receipt", "receipt", "A receipt! Want me to note what you bought and the total?", "Note it",
     "make a note of the receipt total on my screen"),
    (r"order\s+(?:confirm|#|number)|thank\s+you\s+for\s+your\s+order", "order", "Order confirmed. Want me to keep the "
     "order number and delivery date?", "Save it", "make a note of the order number and delivery date on my screen"),
    (r"track(?:ing)?\s+(?:your\s+)?(?:package|order|shipment)|delivery\s+status", "tracking",
     "Tracking a package? I can save the tracking number so you can just ask me later.", "Save it",
     "make a note of the tracking number on my screen"),
    (r"flight|boarding|airline|itinerary", "flight", "Trip coming up? I can save your flight details and remind you to "
     "check in the day before.", "Save & remind", "make a note of the flight details on my screen"),
    (r"hotel|airbnb|booking\.com|reservation", "stay", "Booking a stay? Want me to keep the address and dates handy?",
     "Save it", "make a note of the booking details on my screen"),
    (r"recipe|ingredients", "recipe", "Cooking this? I can turn the ingredients into a shopping list in Notes.",
     "Make a list", "make a shopping list from the recipe on my screen"),
    (r"job|careers|application|apply\s+now|indeed|linkedin", "job", "Applying for a job? I can help tailor your resume "
     "or write a cover letter for it.", "Help me apply", "help me write a cover letter for the job on my screen"),
    (r"resume|cv\b|curriculum", "resume", "Working on your resume? Want feedback on how to make it stronger?",
     "Review it", "review the resume on my screen and suggest improvements"),
    (r"\btax(?:es)?\b|irs|w-?2|1099", "tax", "Doing taxes? I can explain any box or term in plain English.", "Explain",
     "explain the tax form on my screen in simple words"),
    (r"lease|contract|agreement|terms\s+(?:of|and)\s+(?:service|conditions)", "contract", "Reading something legal? "
     "I can summarize what you're agreeing to and point out anything unusual.", "Summarize it",
     "summarize the agreement on my screen and point out anything unusual"),
    (r"how\s+to|tutorial|step\s+by\s+step|guide", "howto", "Following a how-to? I can turn it into a step-by-step lesson "
     "and point at each button for you.", "Teach me", "teach me what this tutorial on my screen shows"),
    (r"error|exception|failed|crash|not\s+responding|problem\s+loading", "error", "Something went wrong there. Want me to "
     "explain the error and what to do?", "Explain it", "explain the error on my screen and how to fix it"),
    (r"\b404\b|page\s+not\s+found|this\s+site\s+can.?t\s+be\s+reached", "404", "That page didn't load. Want me to find "
     "another way to it (or check if the site is down)?", "Help me", "this page won't load, what should i do"),
    (r"software\s+update|update\s+available|new\s+version", "update", "An update is waiting. Want to know what's new "
     "and if it's worth installing now?", "Tell me", "is it worth installing this update now"),
    (r"checkout|cart|basket", "checkout", "About to buy? I can quickly check if there's a better price elsewhere.",
     "Compare prices", "is there a better price for what's in my cart"),
    (r"sign\s*up|create\s+(?:an\s+)?account|register", "signup", "Signing up for something? Tip: use a strong, unique "
     "password from your password manager (I never see passwords).", "OK", "ok"),
    (r"password\s+reset|forgot\s+(?:your\s+)?password", "pwreset", "Resetting a password: check your email for the "
     "link, and use a new password you haven't used anywhere else.", "OK", "ok"),
    (r"syllabus|assignment|homework|due\s+date|canvas|blackboard|google\s+classroom", "school", "Schoolwork! Want me to "
     "add the due dates to your reminders?", "Add due dates", "add the due dates on my screen to my reminders"),
    (r"quiz|exam|test\s+prep|flashcards|quizlet", "study", "Studying? I can quiz you on this, out loud or in the chat.",
     "Quiz me", "quiz me on what's on my screen"),
    (r"lecture|course|lesson|khan|coursera|udemy", "course", "Taking a course? I can take notes while it plays.",
     "Take notes", "listen and take notes on this lecture"),
    (r"wikipedia", "wiki", "Want the short version of this article?", "Summarize", "summarize the article on my screen"),
    (r"github|stack\s*overflow|documentation|docs\b|api\s+reference", "devdocs", "Reading docs? Ask me to explain any "
     "part in plain English.", "Explain", "explain the documentation on my screen simply"),
    (r"news|breaking|headline|cnn|bbc|reuters|nytimes", "news", "Want the key points of this story in 3 bullets?",
     "Summarize", "summarize the news article on my screen in 3 bullets"),
    (r"youtube", "youtube", "Want a quick summary of this video, or notes of the steps it shows?", "Summarize",
     "summarize what i'm watching"),
    (r"podcast", "podcast", "Want notes from this podcast while you listen?", "Take notes", "listen and take notes"),
    (r"amazon|ebay|walmart|best\s*buy|target\.com|etsy", "shopping", "Shopping? I'll remember prices you look at, so "
     "you can ask me later what something cost.", "OK", "ok"),
    (r"zillow|realtor|apartments|rent", "home", "House hunting? I can keep a list of the places you look at with prices.",
     "Start a list", "make a note of the listing on my screen"),
    (r"bank|credit\s*card|statement", "money", "Looking at money stuff: I never read banking pages, but I can explain "
     "any money term you ask about.", "OK", "ok"),
    (r"translate|spanish|french|german|japanese|duolingo", "language", "Learning a language? I can quiz you or "
     "translate anything on your screen.", "Translate", "translate what's on my screen into english"),
    (r"maps|directions|route", "route", "Going somewhere? I can save the address and set a reminder to leave on time.",
     "Remind me", "remind me to leave on time for my trip"),
    (r"weather", "weather", "Checking the weather? Want me to tell you each morning in your briefing?", "Sure",
     "good morning"),
    (r"netflix|hulu|disney\+|prime\s+video|max\b", "watching", "Movie night? Want me to dim the screen and turn on "
     "Night Shift?", "Set it up", "dim the screen and turn on night shift"),
    (r"spreadsheet|budget", "budget", "Working on a budget? I can total things up or spot where most money goes.",
     "Help me", "summarize the budget on my screen"),
    (r"meeting\s+notes|agenda|minutes", "agenda", "Got a meeting coming? I can turn this agenda into a checklist.",
     "Make a checklist", "make a note checklist from the agenda on my screen"),
    (r"form|questionnaire|survey|application\s+form", "form", "Filling in a form? I can fill it from things you've "
     "told me (you check it before anything is sent).", "Fill it in", "fill in this form"),
    (r"google\s+search|search\s+results|bing|duckduckgo", "search", "Not finding it? Tell me what you're really "
     "looking for and I'll dig.", "Help me search", "help me find what i'm searching for"),
    (r"reddit|forum|community", "forum", "Want the gist of this thread without reading it all?", "Summarize",
     "summarize the thread on my screen"),
    (r"pdf|\.pdf", "pdfpage", "Long PDF? I can pull out the key parts.", "Summarize", "summarize the pdf on my screen"),
    (r"calendar|event|invite", "invite", "An invite? I can add it to your calendar and remind you before.",
     "Add it", "add the event on my screen to my calendar"),
    (r"insurance|claim|policy", "insurance", "Insurance paperwork is confusing. Want it explained simply?", "Explain",
     "explain the insurance document on my screen simply"),
    (r"doctor|appointment|clinic|pharmacy|prescription", "health", "Appointment details? I can save them and remind "
     "you the day before.", "Save & remind", "make a note of the appointment on my screen"),
    (r"subscription|renew|trial\s+ends|billing", "subscription", "A subscription or free trial? Want a reminder before "
     "it renews?", "Remind me", "remind me 2 days before this subscription renews"),
    (r"ticket|concert|event\s+tickets|eventbrite", "tickets", "Got tickets? I'll keep the date and remind you.",
     "Save it", "make a note of the event details on my screen"),
    (r"warranty|serial\s+number|product\s+registration", "warranty", "Want me to keep the warranty details so you "
     "can find them later?", "Save it", "make a note of the warranty details on my screen"),
]
for title_re, pid, say, label, request in PAGES:
    _add(Idea(f"page-{pid}", say, label, request, title=title_re, dwell=1.5, cool_h=24 * 2,
              info=request in ("ok",)))

# ---- 3. the rhythm of the day -----------------------------------------------------------------------------------------
_add(
    Idea("day-morning", "Good morning! Want your briefing (weather, today's events, reminders)?", "Briefing",
         "good morning", hours=(5, 11), cool_h=20),
    Idea("day-plan", "Want to pick the 3 most important things for today? I'll keep them in your list.", "Plan my day",
         "help me plan the 3 most important things for today", hours=(7, 11), days=(0, 1, 2, 3, 4), active=10, cool_h=20),
    Idea("day-lunch", "It's lunchtime. Step away for a bit? I'll keep things here.", "Remind me in 30",
         "remind me to come back from lunch in 30 minutes", hours=(12, 14), active=120, cool_h=20),
    Idea("day-afternoon-slump", "Afternoon slump? A 5-minute walk helps more than coffee.", "Break timer",
         "remind me to take a break in 5 minutes", hours=(14, 17), active=100, cool_h=20),
    Idea("day-wrap", "Wrapping up? Want a short summary of what you did today?", "Summarize my day",
         "how did i spend my time today", hours=(17, 20), days=(0, 1, 2, 3, 4), active=30, cool_h=20),
    Idea("day-tomorrow", "Want to note what to start with tomorrow, so it's easy to pick up?", "Plan tomorrow",
         "help me write a short plan for tomorrow", hours=(17, 21), days=(0, 1, 2, 3, 4), active=60, cool_h=20),
    Idea("day-late", "It's getting late. Want warmer screen colors and a reminder to wind down in 30 minutes?",
         "Wind down", "turn on night shift then remind me to wind down in 30 minutes", hours=(22, 2), active=20, cool_h=20),
    Idea("day-very-late", "It's past 1 am. Your future self says: sleep is a superpower.", "Remind me in 15",
         "remind me to go to bed in 15 minutes", hours=(1, 4), active=15, cool_h=20),
    Idea("week-monday", "New week! Want to look at what's coming up and set your top goals?", "Plan my week",
         "help me plan my week", days=(0,), hours=(8, 12), active=10, cool_h=24 * 6),
    Idea("week-friday", "It's Friday afternoon: want a quick review of your week?", "Review my week",
         "how did i spend my time this week", days=(4,), hours=(14, 19), active=30, cool_h=24 * 6),
    Idea("week-sunday", "Sunday evening: want to set up the week ahead (reminders, calendar, to-dos)?", "Set up my week",
         "help me get ready for the week", days=(6,), hours=(17, 22), active=5, cool_h=24 * 6),
    Idea("month-start", "New month: a good time to check subscriptions and bills. Want a reminder list?", "Make a list",
         "make a note: check subscriptions and bills this month", need={"monthday_lt": 3}, active=10, cool_h=24 * 20),
)
for minutes, (iid, say, label, req) in {
        45: ("eyes", "Quick eye break: look at something 20 feet away for 20 seconds.", "OK", "ok"),
        75: ("stretch", "You've been at it a while. Stand up and stretch for a minute?", "Remind me in 5",
             "remind me to stretch in 5 minutes"),
        110: ("water", "Time for some water? Staying hydrated helps focus.", "OK", "ok"),
        150: ("walk", "Two and a half hours in a row! A short walk would do you good.", "Take a break",
              "remind me to take a break in 10 minutes"),
        200: ("long-day", "That's a long stretch. Want me to hold suggestions so you can finish up?", "Focus mode",
              "help me focus for 30 minutes"),
}.items():
    _add(Idea(f"health-{iid}", say, label, req, active=minutes, cool_h=3, info=req == "ok"))
_add(Idea("health-posture", "Posture check: shoulders down, screen at eye level.", "OK", "ok", active=60, cool_h=6,
          info=True))

# ---- 4. the health of the Mac --------------------------------------------------------------------------------------------
_add(
    Idea("mac-restart", "Your Mac hasn't restarted in over 2 weeks. A restart can make it feel faster. Want a reminder "
         "tonight?", "Remind me tonight", "remind me to restart my mac tonight at 9", need={"uptime_gt": 14}, cool_h=72),
    Idea("mac-low-space", "You're under 20 GB free. Want me to find the biggest files you might not need?",
         "Find big files", "find the biggest files in my downloads", need={"disk_lt": 20}, cool_h=72),
    Idea("mac-very-low-space", "Your disk is almost full (under 5 GB). Things will get slow. Let's free space now?",
         "Help me", "show me how to free up disk space on my mac", need={"disk_lt": 5}, cool_h=12),
    Idea("mac-many-apps", "Lots of apps open. Want me to quit the ones you haven't used in an hour?", "Tidy up apps",
         "quit the apps i haven't used in an hour", need={"apps_gt": 15}, cool_h=6),
    Idea("mac-battery-20", "Battery's at 20%. Want me to dim the screen to stretch it?", "Dim it", "dim the screen",
         need={"battery_lt": 21, "charging_is": False}, cool_h=4),
    Idea("mac-battery-full", "Fully charged and still plugged in. Unplug for a while to keep the battery healthy.",
         "OK", "ok", need={"battery_gt": 99, "charging_is": True}, active=90, cool_h=24, info=True),
    Idea("mac-downloads", "Your Downloads folder is getting big. Want it sorted into folders?", "Tidy Downloads",
         "tidy my downloads folder", need={"downloads_gt": 30}, cool_h=24 * 5),
    Idea("mac-desktop", "Your desktop is filling up. Want it sorted?", "Tidy desktop", "tidy my desktop",
         need={"desktop_gt": 20}, cool_h=24 * 5),
    Idea("mac-dupes", "Want me to check Downloads for duplicate files (only extra copies get moved, nothing deleted)?",
         "Find duplicates", "find duplicate files in my downloads", need={"downloads_gt": 60}, cool_h=24 * 10),
    Idea("mac-backup-tip", "When did you last back up? I can check Time Machine for you.", "Check backups",
         "are my backups working", cool_h=24 * 14, active=30),
    Idea("mac-night-volume", "It's late and your volume is up. Turn it down?", "Lower volume", "turn the volume down",
         hours=(23, 6), need={"volume_gt": 70}, cool_h=20),
    Idea("mac-bright-night", "Bright screen late at night. Dim it a bit?", "Dim it", "dim the screen", hours=(22, 6),
         need={"brightness_gt": 80}, cool_h=20),
)

# ---- 5. learning and new apps ------------------------------------------------------------------------------------------
_add(
    Idea("learn-new-app", "First time in this app? Want a 1-minute tour (I'll point at the main buttons)?", "Tour",
         "give me a quick tour of this app", need={"newapp_is": True}, dwell=0.5, cool_h=1),
    Idea("learn-shortcuts", "You've used this app a lot. Want the 3 keyboard shortcuts that'd save you the most time?",
         "Show me", "what are the most useful keyboard shortcuts in this app", dwell=30, cool_h=24 * 7),
    Idea("learn-settings-lost", "Been in Settings a while. Tell me what you want to change and I'll point at it.",
         "Find it", "where is the setting i'm looking for", app=r"system settings", dwell=3, cool_h=12),
)

# ---- 6. many more, generated from everyday activities (each a real, separate idea) ---------------------------------------
ACTIVITIES = [
    # (title regex, id, what it is, idea about saving / reminding / learning / summarizing)
    ("wedding|birthday|party|gift", "event-gift", "an event", "Planning something? I can keep a checklist and remind you of the date."),
    ("gym|workout|fitness|exercise", "fitness", "a workout", "Working out? I can time your sets or play a workout playlist."),
    ("meal\\s*plan|diet|calorie|nutrition", "meals", "meal planning", "Planning meals? I can make a shopping list from it."),
    ("budget|expense|spending|savings", "money-plan", "money planning", "Want me to add up these numbers for you?"),
    ("vacation|trip|travel|itinerary", "travel", "a trip", "Planning a trip? I can keep a packing list and the dates."),
    ("car|vehicle|dealership|auto", "car", "car stuff", "Car shopping? I'll remember prices and models you look at."),
    ("school|college|university|admissions", "college", "school applications", "Applications? I can track deadlines for you."),
    ("scholarship|grant", "scholarship", "a scholarship", "Want me to note the deadline and requirements?"),
    ("volunteer|charity|donate", "volunteer", "volunteering", "Want a reminder for the date and time?"),
    ("church|service|sermon", "service", "a service", "Want notes from it while you listen?"),
    ("baby|pregnan|parent", "parenting", "parenting info", "Want me to save the important bits as a note?"),
    ("pet|vet|dog|cat", "pets", "pet care", "Vet appointment or care tips? I can save them and remind you."),
    ("garden|plant|seeds", "garden", "gardening", "Want watering reminders?"),
    ("diy|repair|fix\\s+(?:a|my)|how\\s+to\\s+replace", "diy", "a repair", "Fixing something? I can turn the steps into a checklist."),
    ("moving|movers|change\\s+of\\s+address", "moving", "a move", "Moving? I can keep a moving checklist."),
    ("doctor|symptom|medicine|medication", "meds", "health info", "Want a reminder to take medicine at the same time daily?"),
    ("concert|tour\\s+dates|festival", "concert", "a concert", "Want me to remind you when tickets go on sale?"),
    ("sale|discount|coupon|promo\\s*code", "deal", "a deal", "Want me to note the code so you have it at checkout?"),
    ("crypto|stocks|portfolio|investing", "investing", "investing", "Want me to explain any term on this page?"),
    ("real\\s+estate|mortgage|loan", "mortgage", "a loan", "Loan numbers? I can work out monthly payments for you."),
    ("resume|portfolio|cover\\s+letter", "career-docs", "career documents", "Want a second pair of eyes on this?"),
    ("interview|interviewing", "interview", "an interview", "Interview coming? I can quiz you with practice questions."),
    ("presentation|pitch|speech", "speech", "a talk", "Practicing a talk? I can time you and give feedback."),
    ("essay|paper|thesis|report", "essay", "writing", "Writing an essay? I can check structure and clarity."),
    ("citation|bibliography|references|apa|mla", "citations", "citations", "Need citations formatted? I can help."),
    ("math|algebra|calculus|equation", "math", "math", "Stuck on a problem? I can work it out step by step."),
    ("science|biology|chemistry|physics", "science", "science", "Want a simple explanation of this topic?"),
    ("history|historical|war\\s+of|century", "history", "history", "Want a quick timeline of this?"),
    ("poem|poetry|song\\s+lyrics", "poetry", "poetry", "Want to know what it means, line by line?"),
    ("code|programming|python|javascript|swift", "learn-code", "coding", "Learning to code? I can explain any line."),
    ("photography|camera|lens", "photo-tips", "photography", "Want tips for what you're shooting?"),
    ("knit|crochet|sew|pattern", "crafts", "crafts", "Want the pattern steps as a checklist?"),
    ("game\\s+guide|walkthrough|wiki", "game-guide", "a game guide", "Stuck in a game? Ask me the level and I'll help."),
    ("anime|manga|series|season\\s+\\d", "shows", "a show", "Want to keep track of where you are in this show?"),
    ("book|novel|goodreads|kindle", "books", "a book", "Want notes or a summary of what you're reading?"),
    ("podcast|episode", "episodes", "an episode", "Want me to keep a list of episodes to listen to?"),
    ("news|election|politics", "civic", "news", "Want both sides of this story summarized?"),
    ("weather|storm|hurricane|snow", "storm", "the weather", "Bad weather coming? Want a reminder to prepare?"),
    ("sports|nba|nfl|soccer|scores", "sports", "sports", "Want me to tell you the score when you ask?"),
    ("charity|fundraiser|gofundme", "fundraiser", "a fundraiser", "Want to save this to read again later?"),
]
_TEMPLATES = [
    ("save", "{idea}", "Save it", "make a note of the important details of {what} on my screen", 2),
    ("explain", "Questions about {what}? Ask me anything about it in plain English.", "Explain", "explain {what} on my screen simply", 4),
    ("remind", "Want a reminder about {what} for tomorrow?", "Remind me", "remind me about {what} tomorrow", 6),
    ("summary", "Want the key points of this {what} page in 3 bullets?", "Summarize", "summarize the {what} page on my screen", 3),
    ("brain", "Save this {what} page to your brain so you can ask me about it later?", "Save to my brain", "save this page to my brain", 5),
]
for title_re, aid, what, idea in ACTIVITIES:
    for kind, say, label, req, dwell in _TEMPLATES:
        _add(Idea(f"act-{aid}-{kind}", say.format(idea=idea, what=what), label, req.format(what=what), title=title_re,
                  dwell=dwell, cool_h=24 * 3))


def context(app_name: str, title: str, dwell_s: float, active_s: float, now: float, extra: dict) -> dict:
    lt = time.localtime(now)
    c = {"app": app_name or "", "title": title or "", "dwell": dwell_s / 60, "active": active_s / 60, "hour": lt.tm_hour,
         "weekday": lt.tm_wday, "monthday": lt.tm_mday}
    c.update({k: v for k, v in (extra or {}).items() if v is not None})
    return c


def candidates(c: dict, limit: int = 3) -> list[Idea]:
    """The ideas that fit right now, most specific first (page > app > activity > rhythm of the day)."""
    out = [i for i in IDEAS if i.matches(c)]
    rank = lambda i: (0 if i.id.startswith("page-") else 1 if i.id.startswith("app-") else  # noqa: E731
                      2 if i.id.startswith(("mac-", "learn-")) else 3 if i.id.startswith("act-") else 4)
    return sorted(out, key=rank)[:limit]
