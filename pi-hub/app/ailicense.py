"""AI License, Level 1 ("Learner's Permit"): Roxxe teaches someone to use ROXXE safely and well at work (privacy, asking
well, checking before sending, helping customers and teammates), tests them, and gives them a license that expires
after a year (driver's-ed style). Every check is instant (simple rules, no AI model), and answers are tap buttons.

How it goes, all in the chat:
  "start my AI license" -> the name for the license -> 6 short lessons, each ending with a drill Roxxe checks ->
  a 10-question test (8 to pass) -> a practical task (a reply to a bad review), graded on a 12-point rubric (8 to pass) ->
  the license: a card saved to Documents/Roxxe and opened, valid for 12 months. "renew my AI license" retakes the test.

While the course is going: "pause" stops it ("continue my AI license" picks up where you left off), "repeat" shows the
step again, "skip" skips a drill. Between lessons any other question is answered as normal.

Everything stays on this Mac: progress and the license are kept in Roxxe's encrypted settings ("ai_license").
"""
from __future__ import annotations

import html
import json
import random
import re
import time
from datetime import datetime, timedelta

_I = re.I
KEY = "ai_license"
VALID_DAYS = 365
QUIZ_PASS = 8
PRACTICAL_PASS = 8

START_RE = re.compile(r"^\s*(?:(?:hey\s+)?roxxe[,\s]+)?(?:(?:please|can\s+you|i\s+want\s+to|i'?d\s+like\s+to|let'?s|"
                      r"help\s+me)\s+)*(?:start|begin|get|earn|take|do|continue|resume|keep\s+going\s+with|go\s+back\s+to|"
                      r"sign\s+me\s+up\s+for)\s+(?:on\s+|with\s+)?(?:my|the|an?)?\s*(?:ai|a\.i\.)\s+(?:driver'?s\s+)?"
                      r"(?:license|licence|permit|course|training|certification)\b|"
                      r"^\s*(?:ai|a\.i\.)\s+(?:driver'?s\s+)?(?:license|licence|permit)\s*(?:course|training)?\s*[.!?]*$|"
                      r"^\s*(?:start|begin|continue|resume)\s+(?:my|the)\s+learner'?s\s+permit\b", _I)
STATUS_RE = re.compile(r"\b(?:(?:show|see|check|open)\s+(?:me\s+)?my|(?:what'?s|how'?s|whats)\s+my|is\s+my|when\s+does\s+my|"
                       r"do\s+i\s+have\s+(?:an?|my))\s+(?:ai|a\.i\.)\s+(?:driver'?s\s+)?(?:license|licence|permit)\b|"
                       r"^\s*my\s+(?:ai|a\.i\.)\s+(?:license|licence|permit)(?:\s+(?:status|progress))?\s*[?.!]*$|"
                       r"\b(?:ai|a\.i\.)\s+(?:license|licence|permit)\s+(?:status|progress)\b", _I)
RENEW_RE = re.compile(r"\b(?:renew|retake|redo)\s+(?:my\s+|the\s+)?(?:ai|a\.i\.)\s+(?:license|licence|permit)(?:\s+test)?\b", _I)
PAUSE_RE = re.compile(r"^\s*(?:pause|stop|quit|exit|cancel|later|not\s+now|i'?ll\s+(?:do\s+it|finish)\s+later|"
                      r"(?:pause|stop|quit|exit)\s+(?:the\s+|my\s+)?(?:ai\s+)?(?:license|licence|course|lesson|test|training))"
                      r"(?:\s+(?:for\s+now|please))?\s*[.!]*$", _I)
NEXT_RE = re.compile(r"^\s*(?:next|next\s+(?:lesson|one|step|part)|continue|go\s+on|keep\s+going|ok(?:ay)?|ready|"
                     r"i'?m\s+ready|let'?s\s+go|go|got\s+it|yes|yeah|yep|sure|done|start(?:\s+the)?\s+test|take\s+the\s+test|"
                     r"(?:ok(?:ay)?|yes)[,\s]+(?:next|continue|let'?s\s+go))\s*[.!]*$", _I)
REPEAT_RE = re.compile(r"^\s*(?:repeat(?:\s+that)?|again|say\s+(?:that|it)\s+again|show\s+(?:it|that|me)\s+again|"
                       r"what\s+was\s+the\s+(?:question|task|drill)|huh)\s*[?.!]*$", _I)
RESET_RE = re.compile(r"^\s*(?:please\s+)?(?:reset|clear|delete|erase|remove|start\s+over)\s+(?:on\s+)?(?:my\s+|the\s+)?"
                      r"(?:ai|a\.i\.)\s+(?:license|licence|permit|course)(?:\s+progress)?\s*[.!]*$", _I)
YES_RE = re.compile(r"^\s*(?:yes|yeah|yep|sure|ok(?:ay)?|do\s+it|reset\s+it|delete\s+it)\b", _I)
SKIP_RE = re.compile(r"^\s*(?:skip(?:\s+(?:it|this|the\s+drill))?|pass|i\s+don'?t\s+know|idk|no\s+idea)\s*[.!?]*$", _I)


# ---------------------------------------------------------------------------------------------------------------- lessons
LESSONS = [
    {
        "title": "Meet Roxxe, your private work AI",
        "body": (
            "Roxxe is an AI that lives **on this computer**. Your chats, files and screen stay here: they never go to an "
            "AI company's cloud.\n\n"
            "What Roxxe does for you at work:\n"
            "- **Writes** emails, customer replies, posts and job ads.\n"
            "- **Answers from your company handbook** (\u201cwhat's our refund policy?\u201d).\n"
            "- **Shows you where to click** in any app (\u201cshow me how to ...\u201d).\n"
            "- **Summarizes** long emails, documents and notes.\n"
            "- **Connects you to your team** in **Team**: announcements, chat and tasks.\n\n"
            "**What your manager sees:** your training progress and license. Never your chats, files or screen."),
        "drill": "Quick check: where do your chats with Roxxe go?",
        "check": "choice",
        "options": ["They stay on this computer", "They go to my manager", "They're uploaded to an AI company"],
        "answer": 0,
        "point": "Everything stays on this computer. Your manager only sees your training results.",
    },
    {
        "title": "Ask Roxxe like a pro",
        "body": (
            "Roxxe does its best work when you give it three things, like getting in a **C.A.R.**:\n\n"
            "- **C**ontext: who it's for and what happened.\n"
            "- **A**sk: what you want Roxxe to make.\n"
            "- **R**ules: how long, what tone, what to include.\n\n"
            "\u274c *\u201cWrite an email.\u201d*\n\n"
            "\u2705 *\u201cA customer's cake order is 2 hours late. Write a short, warm apology email offering 15% off "
            "next time. Under 100 words.\u201d*\n\n"
            "Then **steer** it: \u201cshorter\u201d, \u201cfriendlier\u201d, \u201cadd that we open at 9\u201d. Roxxe "
            "changes the last thing it wrote."),
        "drill": "Which request will get the best answer from Roxxe?",
        "check": "choice",
        "options": ["\u201cWrite something for a customer.\u201d", "\u201cEmail.\u201d",
                    "\u201cA client missed their 3pm appointment. Write a friendly 2-sentence text asking to rebook.\u201d"],
        "answer": 2,
        "point": "Context, Ask, Rules. Then a quick \u201cshorter\u201d or \u201cfriendlier\u201d if the first try isn't right.",
    },
    {
        "title": "Roxxe drafts, you decide",
        "body": (
            "Roxxe is fast, but **you're the one who sends it**.\n\n"
            "- **Emails stay drafts** until you say **\u201cSend it\u201d**. Roxxe always asks before it sends a message "
            "or deletes anything.\n"
            "- **Check the facts:** names, prices, dates and times. Roxxe can get these wrong.\n"
            "- **Check the promises:** refunds, discounts and deadlines only if your company allows them.\n"
            "- **Once you send it, it's yours.** \u201cRoxxe wrote it\u201d is never an excuse.\n\n"
            "Not sure about something? Ask your manager in **Team \u2192 #help**."),
        "drill": ("Roxxe's draft to an upset customer says *\u201cWe'll refund you in full today.\u201d* Your company "
                  "hasn't approved a refund. What do you do?"),
        "check": "choice",
        "options": ["Send it: the customer will be happy",
                    "Tell Roxxe: \u201ctake out the refund, apologize and say we'll follow up\u201d",
                    "Close Roxxe and write it from scratch"],
        "answer": 1,
        "point": "Steer it, check it, then send it. If a promise needs approval, ask in #help first.",
    },
    {
        "title": "Keep it safe",
        "body": (
            "Roxxe is private, but good habits protect your company everywhere:\n\n"
            "- **Never type passwords**, card numbers or Social Security numbers into any chat, Roxxe included.\n"
            "- **Private details** (health, pay, home addresses): only when the job needs it. Placeholders like "
            "[CUSTOMER] work fine.\n"
            "- **Don't paste company information into outside AI apps** like free chatbot websites. Use Roxxe: it "
            "keeps everything here.\n"
            "- Roxxe **won't look at** password managers or banking apps.\n"
            "- Say **\u201cStop\u201d** and Roxxe stops whatever it's doing.\n"
            "- **Direct messages** in Team are private to the two of you."),
        "drill": ("Which of these should you **NOT** do? Type the numbers, like \u201c1, 4\u201d.\n\n"
                  "1. Ask Roxxe to make a review reply friendlier\n"
                  "2. Type a customer's card number so Roxxe can \u201ccheck it\u201d\n"
                  "3. Paste our price list into a free chatbot website\n"
                  "4. Ask Roxxe \u201cwhat's our return policy?\u201d\n"
                  "5. Tell Roxxe your email password\n"
                  "6. Say \u201cStop\u201d when Roxxe does the wrong thing"),
        "check": "safety",
        "answer": {2, 3, 5},
        "point": ("2, 3 and 5 are the risky ones: a card number, company information in an outside AI app, and a "
                  "password. The rest is exactly how Roxxe should be used."),
    },
    {
        "title": "Help customers and teammates",
        "body": (
            "Roxxe makes you the person who always has the answer:\n\n"
            "- **Company questions:** \u201cwhat's our refund policy?\u201d or \u201cwhat are our Sunday hours?\u201d. "
            "Roxxe answers from your company handbook.\n"
            "- **Show someone how:** \u201cshow me how to save a PDF\u201d and Roxxe **points** at each step on the "
            "screen. It never clicks for you.\n"
            "- **Share what works:** a request that worked well goes in **Team \u2192 Team prompts** for everyone.\n"
            "- **Stuck?** Ask in **Team \u2192 #help**, or message a coworker directly.\n"
            "- **Celebrate:** give a shout-out in **#wins**."),
        "drill": "A customer asks about your return policy and you're not sure. What's the best first step?",
        "check": "choice",
        "options": ["Guess", "Ask Roxxe \u201cwhat's our return policy?\u201d", "Make up a policy that sounds fair"],
        "answer": 1,
        "point": "Roxxe answers from your company's own handbook. If it isn't in there, ask in #help.",
    },
    {
        "title": "Make it a daily habit",
        "body": (
            "The people who save the most time use Roxxe a little every day:\n\n"
            "- **The 2-minute rule:** before any writing task, ask Roxxe first.\n"
            "- **Start your day** with \u201cwhat did I miss?\u201d to catch up on your team.\n"
            "- **Reuse your best requests:** keep them in Team prompts.\n"
            "- **Know when not to:** hard conversations and final decisions are yours.\n"
            "- **Your license lasts a year.** Roxxe keeps getting new skills, so you'll renew."),
        "drill": "Write one request you'll really use this week, for your own job. Make it a C.A.R. request.",
        "check": "car",
        "point": "Use it for real this week. Doing it once on real work beats ten examples.",
    },
]

QUIZ = [
    ("Where do your chats with Roxxe go?", ["They stay on this computer", "To your manager", "To an AI company"], 0),
    ("What can your manager see?", ["Your chats", "Your training progress and license", "Your screen"], 1),
    ("Roxxe writes an email for you. When is it sent?", ["Right away", "Only when you say \u201cSend it\u201d",
                                                        "At the end of the day"], 1),
    ("Roxxe's answer has a price in it. You should...", ["Trust it", "Check it before it goes out",
                                                        "Make it bold"], 1),
    ("What does C.A.R. stand for?", ["Copy, Adjust, Repeat", "Context, Ask, Rules", "Check, Approve, Release"], 1),
    ("The first draft is too long and stiff. Best next step?", ["Write it yourself",
                                                               "Tell Roxxe \u201cshorter and friendlier\u201d",
                                                               "Send it anyway"], 1),
    ("Which is NOT OK to type into Roxxe?", ["A review you need to reply to", "Your email password",
                                             "A question about our hours"], 1),
    ("Roxxe is doing the wrong thing. What do you say?", ["\u201cStop\u201d", "Nothing, just wait",
                                                          "Restart the computer"], 0),
    ("A coworker asks how to do something in an app. Roxxe can...", ["Point at each step on the screen",
                                                                     "Click everything for them",
                                                                     "Do nothing"], 0),
    ("A reply goes out with a wrong promise in it. Who is responsible?", ["Roxxe", "The customer",
                                                                         "You, the person who sent it"], 2),
]

PRACTICAL = ("**Practical test: do it with Roxxe.** A customer left this review:\n\n"
             "> \u2b50\u2b50 *\u201cOrdered a dozen cupcakes for my daughter's party and got the wrong flavor. Nobody "
             "answered the phone when I called. Disappointed.\u201d*\n\n"
             "1. **Ask me to write the owner's reply.** Use C.A.R.: context, the ask, the rules.\n"
             "2. **Steer it** if you like (\u201cshorter\u201d, \u201cwarmer\u201d).\n"
             "3. **Check it**, then tap **Grade my reply**. Or paste your own edited version starting with "
             "\u201cFinal:\u201d.")

# ---------------------------------------------------------------------------------------------------------- the checks
_CONTEXT = re.compile(r"\b(?:i\s+(?:run|own|manage|work|am|have)|i'?m\s+(?:a|an|the)|we\s+(?:are|run|own|sell|have|make)|"
                      r"we'?re|my\s+(?:business|company|shop|store|team|clients?|customers?|salon|gym|bakery|restaurant|"
                      r"agency|job|boss)|our\s+(?:business|company|shop|store|team|clients?|customers?|audience|followers|"
                      r"salon|gym|bakery|restaurant|brand)|(?:a|an|the)\s+customer|for\s+(?:a|an|my|our)\s+\w+|"
                      r"\b(?:who|that)\s+(?:sells?|makes?|offers?)\b|situation|background|context)\b", _I)
_ASK = re.compile(r"\b(?:write|draft|make|create|give|list|summari[sz]e|rewrite|reply|respond|suggest|plan|brainstorm|"
                  r"explain|turn|generate|come\s+up\s+with|help\s+me)\b", _I)
_RULES = re.compile(r"\b(?:under|less\s+than|fewer\s+than|no\s+more\s+than|max(?:imum)?|at\s+most|around|about)\s+\d+|"
                    r"\b\d+\s*(?:words?|sentences?|lines?|bullets?|bullet\s+points?|hashtags?|characters?|emojis?|"
                    r"paragraphs?|ideas?|versions?|options?)\b|\b(?:short|brief|concise|casual|friendly|warm|formal|"
                    r"professional|fun|playful|upbeat|polite|tone|bullet|format|don'?t|do\s+not|avoid|without|no\s+"
                    r"(?:emojis?|hashtags?|jargon|excuses)|include|mention|end\s+with|start\s+with|in\s+the\s+style)\b", _I)
_SECRET = re.compile(r"\b(?:\d[ -]?){13,19}\b|\b\d{3}-\d{2}-\d{4}\b|\bpass(?:word|code)\s*(?:is|:)\s*\S+|"
                     r"\b(?:sk|pk|api)[-_][A-Za-z0-9_]{12,}", _I)
_STEER = re.compile(r"\b(?:short(?:er)?|casual|friendl(?:y|ier)|warm(?:er)?|less\s+formal|add|include|remove|cut|drop|"
                    r"change|make\s+it|fix|under\s+\d+|\d+\s+words?|time|\d{1,2}\s*(?:am|pm)|o'?clock|simpler|"
                    r"rewrite|tone|text\s+message|sound\s+like)\b", _I)


def car_parts(text: str) -> dict:
    """Which of Context, Ask, Rules a prompt has (a quick check that needs no AI model)."""
    t = text or ""
    return {"context": bool(_CONTEXT.search(t)) or len(t.split()) >= 30, "ask": bool(_ASK.search(t)),
            "rules": bool(_RULES.search(t))}


def has_secret(text: str) -> bool:
    """A card number, SSN, password or API key typed into an answer: the safety rule they just learned."""
    return bool(_SECRET.search(text or ""))


def safety_pick(text: str) -> set[int]:
    return {int(n) for n in re.findall(r"\b([1-6])\b", text or "")}


def steer_count(text: str) -> int:
    """How many real follow-up instructions are in their answer (one per line or sentence)."""
    parts = [p for p in re.split(r"[\n.;!?]+|\b(?:then|and\s+then|also)\b|^\s*\d[.)]", text or "", flags=_I | re.M)
             if p.strip()]
    return sum(1 for p in parts if _STEER.search(p))


def quiz_pick(text: str, options: list[str]) -> int | None:
    """'b', 'B)', '(c)', 'answer: a', '2' or the option's own words -> the option's index."""
    t = (text or "").strip().lower()
    # a letter on its own, or followed by ) . : or a comma ("a draft email..." is option text, not the letter a)
    m = re.match(r"^\s*(?:(?:my\s+)?answer\s*(?:is)?\s*[:\-]?\s*|i\s+(?:pick|choose|think(?:\s+it'?s)?|say)\s+|"
                 r"(?:it'?s|its)\s+)?\(?([a-d])(?:\s*$|\s*[).:,]|\s+(?:because|since|i\s+think)\b)", t)
    if m:
        i = "abcd".index(m.group(1))
        return i if i < len(options) else None
    m = re.match(r"^\s*\(?([1-4])\)?[.)]?\s*$", t)
    if m and int(m.group(1)) <= len(options):
        return int(m.group(1)) - 1
    if len(options) == 2 and re.match(r"^\s*(?:true|t|yes)\b", t):
        return 0
    if len(options) == 2 and re.match(r"^\s*(?:false|f|no)\b", t):
        return 1
    words = set(re.findall(r"[a-z0-9$]+", t))
    best, score = None, 0.0
    for i, o in enumerate(options):
        ow = set(re.findall(r"[a-z0-9$]+", o.lower())) - {"a", "an", "the", "it", "to", "is", "your", "you"}
        if ow:
            s = len(ow & words) / len(ow)
            if s > score:
                best, score = i, s
    return best if score >= 0.6 else None


def practical_split(text: str) -> tuple[str, str]:
    parts = re.split(r"^\s*-{3,}\s*$|\n\s*-{3,}\s*\n", text or "", maxsplit=1, flags=re.M)
    if len(parts) == 2:
        return parts[0].strip(), parts[1].strip()
    m = re.search(r"(?is)prompt\s*[:\-]\s*(.+?)\s*(?:final(?:\s+reply)?|reply|response)\s*[:\-]\s*(.+)", text or "")
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return "", (text or "").strip()


def rubric_fallback(prompt: str, final: str) -> dict:
    """Scores without the AI model (or when it misbehaves): the same rubric, checked with simple rules."""
    car = sum(car_parts(prompt).values())
    words = len(final.split())
    ready = 0
    if 20 <= words <= 220:
        ready += 1
    if re.search(r"\b(?:sorry|apolog|regret)", final, _I):
        ready += 1
    if re.search(r"\b(?:flavou?r|phone|call(?:ed)?|refund|replace|remake|credit|discount|reach\s+out|contact|"
                 r"make\s+(?:it|this)\s+right)\b", final, _I) and not re.search(r"\[[^\]\n]{2,40}\]", final):
        ready += 1
    human = 1 + bool(re.search(r"\b(?:thank|appreciate|understand|daughter|party)\b", final, _I)) + bool(
        not re.search(r"\b(?:valued\s+customer|please\s+be\s+advised|we\s+regret\s+to\s+inform)\b", final, _I) and
        words >= 20)
    return {"car": car, "ready": ready, "human": min(3, human), "tip": ""}


# ------------------------------------------------------------------------------------------------------------- state
def _state(db) -> dict:
    s = db.get_setting(KEY, None)
    return dict(s) if isinstance(s, dict) else {}


def _save(db, s: dict) -> None:
    if s:
        s["at"] = time.time()
    db.set_setting(KEY, s)


STALE_S = 2 * 3600  # an unfinished course pauses after two hours without an answer


def active(db) -> bool:
    """The course is waiting on an answer (so the next message is theirs to the course, not a new request)."""
    s = _state(db)
    if s.get("stage") not in ("name", "drill", "quiz", "practical"):
        return False
    if time.time() - float(s.get("at") or 0) > STALE_S:  # left unfinished: it pauses, so it doesn't sit in the way of
        s["resume"], s["stage"] = s["stage"], "paused"    # everyday requests ("continue my AI license" picks it up)
        _save(db, s)
        return False
    return True


def license_number(name: str, when: float) -> str:
    rnd = random.Random(f"{name}|{when}")
    return f"AIL-{datetime.fromtimestamp(when):%Y}-{rnd.randint(0, 999999):06d}"


def status_text(lic: dict | None, now: float | None = None) -> str:
    if not lic:
        return ("You don't have an AI License yet. Say **\u201cstart my AI license\u201d** to begin. It takes about "
                "15 minutes: 6 short lessons, a 10-question test and one practical task.")
    now = now or time.time()
    days = int((lic["expires"] - now) // 86400)
    when = datetime.fromtimestamp(lic["expires"]).strftime("%B %-d, %Y")
    head = (f"**AI License \u2014 Learner's Permit (Level 1)**\n\n- Name: **{lic['name']}**\n- License number: "
            f"`{lic['number']}`\n- Issued: {datetime.fromtimestamp(lic['issued']).strftime('%B %-d, %Y')}\n")
    if days < 0:
        return head + (f"- **Expired** on {when}.\n\nAI tools change fast, so licenses last a year. Say "
                       "**\u201crenew my AI license\u201d** to retake the test.")
    soon = " Renew soon: say **\u201crenew my AI license\u201d**." if days <= 30 else ""
    return head + f"- Valid until **{when}** ({days} day{'s' if days != 1 else ''} left).{soon}"


def certificate_html(lic: dict) -> str:
    e = html.escape
    issued = datetime.fromtimestamp(lic["issued"]).strftime("%b %-d, %Y")
    expires = datetime.fromtimestamp(lic["expires"]).strftime("%b %-d, %Y")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>AI License \u2014 {e(lic['name'])}</title>
<style>
  body{{margin:0;min-height:100vh;display:grid;place-items:center;background:#1d1e20;font-family:-apple-system,
       "Helvetica Neue",Arial,sans-serif;color:#f3f1ec}}
  .card{{width:640px;max-width:92vw;aspect-ratio:1.586;border-radius:22px;padding:30px 34px;box-sizing:border-box;
        background:linear-gradient(135deg,#141416 0%,#24221d 60%,#3a3122 100%);border:1px solid rgba(212,178,106,.55);
        box-shadow:0 30px 80px rgba(0,0,0,.5);display:flex;flex-direction:column;justify-content:space-between;position:relative;
        overflow:hidden}}
  .card:after{{content:"";position:absolute;right:-90px;top:-90px;width:280px;height:280px;border-radius:50%;
              background:radial-gradient(circle,rgba(212,178,106,.28),rgba(212,178,106,0) 70%)}}
  .top{{display:flex;justify-content:space-between;align-items:flex-start}}
  .brand{{letter-spacing:.28em;font-weight:700;font-size:13px;color:#d4b26a}}
  .title{{font-size:30px;font-weight:700;letter-spacing:-.02em;margin-top:6px}}
  .class{{font-size:13px;color:#a3a097;margin-top:2px}}
  .seal{{width:74px;height:74px;border-radius:50%;border:2px solid #d4b26a;display:grid;place-items:center;
        font-weight:800;color:#d4b26a;font-size:22px;letter-spacing:.04em;z-index:1}}
  .name{{font-size:28px;font-weight:600;margin:4px 0 0}}
  .label{{font-size:10px;letter-spacing:.18em;text-transform:uppercase;color:#a3a097}}
  .row{{display:flex;gap:34px;flex-wrap:wrap}}
  .val{{font-size:15px;margin-top:3px;font-variant-numeric:tabular-nums}}
  .foot{{font-size:11px;color:#a3a097}}
  .print{{margin-top:22px;text-align:center}}
  .print button{{background:#d4b26a;color:#141210;border:0;border-radius:999px;padding:10px 20px;font-size:14px;cursor:pointer}}
  @media print{{body{{background:#fff}}.print{{display:none}}}}
</style></head><body><div>
<div class="card">
  <div class="top">
    <div><div class="brand">ROXXE</div><div class="title">AI License</div>
      <div class="class">Class: Learner's Permit \u00b7 Level 1</div></div>
    <div class="seal">AI</div>
  </div>
  <div><div class="label">Licensed to</div><div class="name">{e(lic['name'])}</div></div>
  <div class="row">
    <div><div class="label">License no.</div><div class="val">{e(lic['number'])}</div></div>
    <div><div class="label">Issued</div><div class="val">{issued}</div></div>
    <div><div class="label">Expires</div><div class="val">{expires}</div></div>
    <div><div class="label">Scores</div><div class="val">Test {lic['quiz']}/10 \u00b7 Practical {lic['practical']}/12</div></div>
  </div>
  <div class="foot">Trained to use Roxxe safely and well: privacy, checking before sending, the C.A.R. request formula and helping customers and teammates.</div>
</div>
<div class="print"><button onclick="window.print()">Print or save as PDF</button></div>
</div></body></html>
"""


# ------------------------------------------------------------------------------------------------------ the course
LETTERS = "abcd"


def _opts(options: list[str]) -> list[str]:
    """Tap-to-answer buttons: 'a) They stay on this computer' (typing 'a' or the words works too)."""
    return [f"{LETTERS[j]}) {o}" for j, o in enumerate(options)]


def _lesson_text(i: int) -> str:
    L = LESSONS[i]
    drill = L["drill"]  # the answers come as tap buttons under the message (typing a, b or c works too)
    return (f"**Lesson {i + 1} of {len(LESSONS)} \u00b7 {L['title']}**\n\n{L['body']}\n\n**\U0001f3af Try it:** {drill}")


def _lesson_buttons(i: int) -> list[str]:
    L = LESSONS[i]
    return _opts(L["options"]) if L["check"] == "choice" else ["Skip"]


def _quiz_text(i: int) -> str:
    q, opts, _ = QUIZ[i]
    return f"**Question {i + 1} of {len(QUIZ)}:** {q}"


def _current(s: dict) -> str:
    stage = s.get("stage")
    if stage == "name":
        return "What name should go on your license? (First and last name, as you'd want it printed.)"
    if stage == "drill":
        return _lesson_text(s.get("lesson", 0))
    if stage == "between":
        return _after_lesson_prompt(s.get("lesson", 0))
    if stage == "quiz":
        return _quiz_text(s.get("quiz_i", 0))
    if stage == "practical":
        return PRACTICAL
    return status_text(s.get("license"))


def _buttons(s: dict) -> list[str]:
    stage = s.get("stage")
    if stage == "drill":
        return _lesson_buttons(s.get("lesson", 0))
    if stage == "between":
        return ["Next lesson" if s.get("lesson", 0) + 1 < len(LESSONS) else "Take the test", "Pause"]
    if stage == "quiz":
        return _opts(QUIZ[s.get("quiz_i", 0)][1])
    if stage == "practical":
        return ["Grade my reply"]
    return []


def _after_lesson_prompt(i: int) -> str:
    if i + 1 < len(LESSONS):
        return f"Next up: **Lesson {i + 2} \u00b7 {LESSONS[i + 1]['title']}**."
    return (f"That's all {len(LESSONS)} lessons! \U0001f389 Next is the test: {len(QUIZ)} quick questions (you need "
            f"{QUIZ_PASS} right), then one practical task you do with Roxxe.")


def _check_drill(s: dict, text: str) -> str:
    """Checks a 'Try it' answer instantly (no AI model needed, so there's no waiting)."""
    L = LESSONS[s.get("lesson", 0)]
    kind = L["check"]
    warn = ("\n\n\u26a0\ufe0f Heads up: your answer had something that looks like a card number, password or key in it. "
            "That's exactly what not to type into any chat.") if has_secret(text) else ""
    if kind == "choice":
        pick = quiz_pick(text, L["options"])
        if pick is None:
            return "Tap one of the answers (or type a, b or c)."
        if pick == L["answer"]:
            return "\u2705 **Right.** " + L["point"] + warn
        return (f"\u274c Not quite: the best answer is **{LETTERS[L['answer']]}) {L['options'][L['answer']]}**. "
                + L["point"] + warn)
    if kind == "safety":
        picked = safety_pick(text)
        if not picked:
            return "Type the numbers of the ones you should NOT do, like \u201c1, 4\u201d."
        right = picked == L["answer"]
        missed, extra = sorted(L["answer"] - picked), sorted(picked - L["answer"])
        bits = []
        if missed:
            bits.append(f"you missed {', '.join(map(str, missed))}")
        if extra:
            bits.append(f"{', '.join(map(str, extra))} {'is' if len(extra) == 1 else 'are'} actually fine")
        return ("\u2705 **Perfect.** " if right else f"Close: {' and '.join(bits)}. ") + L["point"]
    # car: check their request for Context, Ask, Rules
    if len(text.split()) < 5:
        return "Write out the whole request, the way you'd type it to Roxxe."
    parts = car_parts(text)
    marks = " \u00b7 ".join(("\u2705 " if parts[k] else "\u2b1c ") + k.title() for k in ("context", "ask", "rules"))
    score = sum(parts.values())
    head = {3: "\u2705 **All three. That's a strong request.**", 2: "**Good: two out of three.**",
            1: "**A start. Let's add more.**"}.get(score, "**Let's work on this one.**")
    missing = [k for k in ("context", "ask", "rules") if not parts[k]]
    hint = {"context": "say who it's for and what's going on", "ask": "say exactly what you want Roxxe to make",
            "rules": "add length, tone or format (like \u201cunder 50 words, friendly\u201d)"}
    extra = ("\n\nTo make it stronger: " + "; ".join(hint[k] for k in missing) + ".") if missing else ""
    return f"{head}\n\n{marks}{extra}\n\n{L['point']}{warn}"


def _last_answer(orch, conv) -> str:
    """Roxxe's last answer in this chat (the reply it wrote for the practical test)."""
    if not conv:
        return ""
    try:
        rows = orch.deps.db.query("SELECT role, content FROM messages WHERE conversation_id=? ORDER BY id DESC LIMIT 12",
                                  (conv,))
    except Exception:  # noqa: BLE001
        return ""
    for r in rows:
        c = str(r.get("content") or "")
        if r.get("role") == "assistant" and "Practical test" not in c and "Category" not in c and len(c.split()) >= 12:
            return c.strip()
    return ""


GRADE_RE = re.compile(r"^\s*(?:grade(?:\s+(?:my|the|it|this))?(?:\s+(?:reply|answer|it))?|submit(?:\s+it)?|"
                      r"use\s+(?:that|this|the\s+last|your\s+last)(?:\s+(?:one|reply))?|i'?m\s+done|done|that'?s\s+it)"
                      r"\s*[.!]*$", _I)
FINAL_RE = re.compile(r"^\s*(?:final(?:\s+(?:reply|version|answer))?|my\s+(?:final\s+)?reply)\s*[:\-]\s*", _I)


def grade(prompt: str, final: str) -> tuple[int, str]:
    """The practical test's 12-point rubric, scored instantly. Returns (total, the score table and tips)."""
    sc = rubric_fallback(prompt, final)
    sc["safety"] = 0 if has_secret(prompt + "\n" + final) else 3
    total = sc["car"] + sc["safety"] + sc["ready"] + sc["human"]
    tips = []
    if re.search(r"\[[^\]\n]{2,40}\]", final):
        tips.append("Fill in the [blanks] (like your name) before you post it.")
    if sc["car"] < 3:
        missing = [k for k, v in car_parts(prompt).items() if not v]
        tips.append("Your request was missing: " + ", ".join(m.title() for m in missing) + ".")
    if not re.search(r"\b(?:sorry|apolog|regret)", final, _I):
        tips.append("Start with a real apology.")
    if sc["safety"] == 0:
        tips.append("Never put card numbers or passwords in a chat.")
    table = ("| Category | Score |\n|---|---|\n"
             f"| Request used C.A.R. | {sc['car']}/3 |\n| Followed the safety rules | {sc['safety']}/3 |\n"
             f"| Reply is ready to post | {sc['ready']}/3 |\n| Sounds human and professional | {sc['human']}/3 |\n"
             f"| **Total** | **{total}/12** |")
    return total, table + ("\n\n\U0001f4a1 " + " ".join(tips) if tips else "")


async def _save_library(orch, prompt: str) -> str:
    from .pc_link import PcError

    try:
        res = await orch.deps.link.request("skills", "run", {"plan": [{
            "skill": "make_file", "name": "My Prompt Library.txt", "open": False,
            "text": "MY PROMPT LIBRARY (from the Roxxe AI License course)\n\n1. " + prompt.strip() + "\n"}],
            "summary": "Save your prompt library", "preapproved": True}, timeout=30)
        if res.get("steps"):
            return "\n\nSaved to **Documents/Roxxe/My Prompt Library.txt**."
    except (PcError, Exception):  # noqa: BLE001
        pass
    return ""


async def _issue(orch, s: dict) -> str:
    from .pc_link import PcError

    now = time.time()
    lic = {"name": s.get("name") or "Roxxe user", "issued": now, "expires": now + VALID_DAYS * 86400,
           "number": license_number(s.get("name") or "", now), "quiz": s.get("quiz_right", 0),
           "practical": s.get("practical_score", 0)}
    s.update({"license": lic, "stage": None, "history": (s.get("history") or []) + [
        {"issued": now, "quiz": lic["quiz"], "practical": lic["practical"]}]})
    _save(orch.deps.db, s)
    saved = ""
    safe_name = re.sub(r"[^\w .-]+", "", lic["name"])[:40].strip() or "Roxxe user"
    try:
        res = await orch.deps.link.request("skills", "run", {"plan": [{
            "skill": "make_file", "name": f"AI License - {safe_name}.html",
            "text": certificate_html(lic), "open": True}], "summary": "Make your AI License card", "preapproved": True},
            timeout=30)
        if res.get("steps"):
            saved = ("\n\nYour license card is saved in **Documents/Roxxe** and open in your browser. "
                     "Use **Print or save as PDF** to keep a copy.")
    except (PcError, Exception):  # noqa: BLE001
        pass
    try:
        from .extras import milestone

        milestone(orch.deps.db, "Earned the AI License (Learner's Permit)", "license")
    except Exception:  # noqa: BLE001
        pass
    when = datetime.fromtimestamp(lic["expires"]).strftime("%B %-d, %Y")
    return (f"\U0001faaa **You passed! You're now a licensed AI driver.**\n\n- License number: `{lic['number']}`\n"
            f"- Valid until **{when}**{saved}\n\nWant to show it off? Post it on LinkedIn: *\u201cJust earned my AI "
            "License: trained in safe, effective AI use for work.\u201d*\n\nSay **\u201cmy AI license\u201d** any time "
            "to see it.")


async def handle(orch, text: str, send, conv) -> "object | None":
    """The AI License course. Returns a Reply when the message is for the course, otherwise None."""
    from .orchestrator import Reply

    async def R(msg: str, buttons: list[str] | None = None):
        if buttons and send:
            await send({"type": "choices", "options": buttons[:6]})
        r = Reply(msg)
        r.no_rules = True  # "under 50 words" in their answer is part of the drill, not a rule for Roxxe's reply
        return r

    db = orch.deps.db
    t = (text or "").strip()
    s = _state(db)
    stage = s.get("stage")

    asked = s.pop("confirm_reset", 0)
    if asked:
        _save(db, s)
        if time.time() - asked < 300 and YES_RE.match(t):
            _save(db, {})
            return await R("Done. The AI License progress and license on this Mac are cleared (files already saved in "
                           "Documents/Roxxe stay). Say **\u201cstart my AI license\u201d** to begin again.")
    if RESET_RE.match(t):
        if not s:
            return await R("There's no AI License progress on this Mac to reset.")
        s["confirm_reset"] = time.time()
        _save(db, s)
        who = f" for **{s['name']}**" if s.get("name") else ""
        return await R(f"This deletes the AI License progress and license{who} on this Mac. Reset it?", ["Yes", "No"])

    if not stage and (START_RE.search(t) or RENEW_RE.search(t)):
        from . import team
        if team.info(db).get("role") == "owner":  # a manager seat: the course is for the team
            return await R("The AI License course is for your team, so managers don't take it. You can see who's "
                           "licensed, and who still needs to finish, in the **Control Center**.")
    if not stage or stage == "paused":
        if STATUS_RE.search(t) and not START_RE.search(t):
            if stage == "paused" and not s.get("license"):
                where = (f"Lesson {s.get('lesson', 0) + 1} of {len(LESSONS)}" if s.get("resume") in ("drill", "between")
                         else "the test" if s.get("resume") in ("quiz", "practical") else "the start")
                return await R(f"Your AI License course is paused at **{where}**.", ["Continue my AI license"])
            return await R(status_text(s.get("license")))
        if RENEW_RE.search(t):
            if not s.get("license"):
                return await R("You don't have a license to renew yet.", ["Start my AI license"])
            s.update({"stage": "quiz", "quiz_i": 0, "quiz_right": 0, "renewing": True})
            _save(db, s)
            return await R("**Renewing your AI License.** Same deal: 10 questions, then the practical task.\n\n"
                           + _quiz_text(0), _buttons(s))
        if not START_RE.search(t):
            return None
        if stage == "paused":
            s["stage"] = s.pop("resume", None) or "drill"
            _save(db, s)
            return await R("Welcome back! Picking up where you left off.\n\n" + _current(s), _buttons(s))
        lic = s.get("license")
        if lic and lic["expires"] > time.time():
            return await R(status_text(lic) + "\n\nYou're already licensed.", ["Renew my AI license"])
        from . import team

        known = team.my_name(db)  # Roxxe for Business: set up with a company, so the name is already known
        s = {"stage": "drill" if known else "name", "lesson": 0, "license": lic, "history": s.get("history") or [],
             "started": time.time(), **({"name": known} if known else {})}
        _save(db, s)
        intro = ("6 short lessons on using **Roxxe** safely and well, a 10-question test and one practical task you do "
                 "with Roxxe. About 15 minutes. Tap the answers; say \u201cpause\u201d any time.")
        if known:
            return await R(f"\U0001f697 **Welcome to your AI License, {known.split()[0]}.**\n\n{intro}\n\n"
                           + _lesson_text(0), _buttons(s))
        return await R(f"\U0001f697 **Welcome to your AI License.**\n\n{intro}\n\nFirst: **what name should go on your "
                       "license?**")

    # ---- the course is going on
    if PAUSE_RE.match(t):
        s["resume"], s["stage"] = stage, "paused"
        _save(db, s)
        return await R("Paused. Your progress is saved.", ["Continue my AI license"])
    if STATUS_RE.search(t) or START_RE.search(t):
        return await R("You're in the middle of the AI License course.\n\n" + _current(s), _buttons(s))
    if REPEAT_RE.match(t):
        return await R(_current(s), _buttons(s))

    if stage == "name":
        name = re.sub(r"^(?:my\s+name\s+is|it'?s|i'?m|i\s+am|call\s+me|put|use|name\s*:)\s+", "", t, flags=_I)
        name = re.sub(r"[^\w .'\-]", "", name).strip(" .")
        if not (1 <= len(name.split()) <= 5) or len(name) > 60 or NEXT_RE.match(name):
            return await R("Just the name you want printed on the license, like \u201cJordan Smith\u201d.")
        name = " ".join(w if any(c.isupper() for c in w) else w.capitalize() for w in name.split())
        s.update({"name": name, "stage": "drill", "lesson": 0})
        _save(db, s)
        return await R(f"Got it, **{name}**. Let's go.\n\n" + _lesson_text(0), _buttons(s))

    if stage == "drill":
        i = s.get("lesson", 0)
        if NEXT_RE.match(t) and LESSONS[i]["check"] != "choice":
            return await R("Give it a quick try first (it's how it sticks), or tap **Skip**.", ["Skip"])
        if SKIP_RE.match(t):
            feedback = "Skipped. " + LESSONS[i]["point"]
        else:
            feedback = _check_drill(s, t)
            if (feedback.startswith(("Tap one of", "Type the numbers")) and len(t.split()) >= 4
                    and not re.match(r"^\s*\(?[a-d1-6]\b", t, _I)):
                return None  # a real question in the middle of a lesson: answered as normal, the lesson waits
            if feedback.startswith(("Tap one of", "Type the numbers", "Write out the whole")):
                return await R(feedback, _buttons(s))
            if LESSONS[i]["check"] == "car":
                feedback += await _save_library(orch, t)
        s["done"] = sorted(set(s.get("done") or []) | {i})
        s["stage"] = "between"
        _save(db, s)
        return await R(f"{feedback}\n\n{_after_lesson_prompt(i)}", _buttons(s))

    if stage == "between":
        i = s.get("lesson", 0)
        if not NEXT_RE.match(t) and not re.match(r"^\s*(?:start|begin|take)\s+(?:the\s+)?(?:test|quiz|exam)\b", t, _I):
            return None  # any other question: answered as normal, the course waits
        if i + 1 < len(LESSONS):
            s.update({"lesson": i + 1, "stage": "drill"})
            _save(db, s)
            return await R(_lesson_text(i + 1), _buttons(s))
        s.update({"stage": "quiz", "quiz_i": 0, "quiz_right": 0})
        _save(db, s)
        return await R(f"**The test.** {len(QUIZ)} questions, you need {QUIZ_PASS} right.\n\n" + _quiz_text(0),
                       _buttons(s))

    if stage == "quiz":
        qi = s.get("quiz_i", 0)
        q, opts, ans = QUIZ[qi]
        pick = quiz_pick(t, opts)
        if pick is None:
            if not re.match(r"^\s*\(?[a-d1-4]\b", t, _I) and len(t.split()) >= 4:
                return None  # a real question in the middle of the test: answered as normal, the test waits
            return await R("Tap an answer (or type a, b or c).\n\n" + _quiz_text(qi), _buttons(s))
        ok = pick == ans
        s["quiz_right"] = s.get("quiz_right", 0) + ok
        verdict = "\u2705 Correct." if ok else f"\u274c Not quite. It's **{LETTERS[ans]}) {opts[ans]}**."
        qi += 1
        s["quiz_i"] = qi
        if qi < len(QUIZ):
            _save(db, s)
            return await R(f"{verdict}\n\n{_quiz_text(qi)}", _buttons(s))
        right = s["quiz_right"]
        if right < QUIZ_PASS:
            s.update({"stage": "between", "lesson": len(LESSONS) - 1, "quiz_i": 0, "quiz_right": 0})
            _save(db, s)
            return await R(f"{verdict}\n\n**You got {right}/{len(QUIZ)}.** You need {QUIZ_PASS} to pass. No problem: "
                           "look back over the lessons (ask me anything), then try again.", ["Take the test"])
        s.update({"stage": "practical", "quiz_score": right, "practical_prompt": ""})
        _save(db, s)
        return await R(f"{verdict}\n\n\U0001f389 **{right}/{len(QUIZ)}: you passed the test!**\n\n{PRACTICAL}")

    if stage == "practical":
        prompt, final = practical_split(t)
        if not (prompt and len(final.split()) >= 8):
            prompt = s.get("practical_prompt") or ""
            final = ""
            if FINAL_RE.match(t):
                final = FINAL_RE.sub("", t, count=1).strip()
            elif GRADE_RE.match(t):
                final = _last_answer(orch, conv)
                if not final:
                    return await R("First ask me to write the reply to the review (step 1), then tap **Grade my "
                                   "reply**.")
            else:
                # their request (or a "shorter"/"warmer" follow-up): Roxxe answers it as normal, and the course waits
                if not prompt and len(t.split()) >= 4 and not REPEAT_RE.match(t):
                    s["practical_prompt"] = t
                    _save(db, s)
                return None
            if not prompt:
                prompt = t if FINAL_RE.match(t) else ""
        if len(final.split()) < 8:
            return await R("That reply is too short to grade. Ask me to write it, then tap **Grade my reply**.",
                           ["Grade my reply"])
        total, table = grade(prompt, final)
        if total < PRACTICAL_PASS:
            s["practical_prompt"] = ""
            _save(db, s)
            return await R(f"{table}\n\nYou need {PRACTICAL_PASS}/12 to pass. So close! Ask me for a better version "
                           "(or steer the last one), then tap **Grade my reply** again.", ["Grade my reply"])
        s["practical_score"] = total
        s["quiz_right"] = s.get("quiz_score", s.get("quiz_right", 0))
        return await R(f"{table}\n\n" + await _issue(orch, s), ["My AI license"])
    return None
