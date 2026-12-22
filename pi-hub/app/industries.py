"""Ready-made setups by type of business: the owner picks one and Roxxe starts with sensible rules, a short training
program, the questions worth asking about the company, starter quote lines and the customer questions to try first.

Everything here is a starting point the owner can edit or delete. Nothing is a fact about their company: facts only
come from them or their website (companybrain.py).
"""

from __future__ import annotations

import time

from . import companybrain, rulebook, team

KEY = "industry"


def _mod(title: str, points: list[str], quiz: list[tuple[str, list[str], int]]) -> dict:
    return {"title": title, "points": points, "quiz": [{"q": q, "choices": c, "answer": a} for q, c, a in quiz]}


COMMON_RULES = [
    "Never share a customer's personal details with anyone outside the company.",
    "Don't promise a price, date or discount you haven't checked first.",
    "Reply to every customer message within one business day.",
]

SERVICE_MODULE = _mod("Great customer service", [
    "Answer every call or message politely, and use the customer's name.",
    "If you don't know an answer, say you'll check and get back to them, then do it the same day.",
    "Write down every promise you make to a customer where the team can see it.",
    "When a customer is upset, listen first, say sorry for the trouble, and offer a next step.",
], [("A customer asks something you don't know. What do you do?",
     ["Guess so they aren't kept waiting", "Say you'll check and get back to them the same day", "Tell them to call later"], 1),
    ("What comes first with an upset customer?", ["Explain why it wasn't our fault", "Listen to them", "Offer a discount"], 1)])

INDUSTRIES: dict[str, dict] = {
    "trades": {
        "name": "Plumbing, HVAC or electrical", "icon": "bolt",
        "rules": ["Always give a written quote before starting any job over $200.",
                  "Arrive within the booked time window, or call the customer before it ends.",
                  "Take before-and-after photos of every job.",
                  "Never leave a job site without cleaning up."],
        "module": _mod("On the job", [
            "Confirm the job and the address with the customer the day before.",
            "Explain the problem and the fix in plain words before starting.",
            "Get the customer's OK on the quote before any extra work.",
            "Clean up and show the customer the finished work before you leave.",
        ], [("You find extra work that wasn't on the quote. What first?",
             ["Do it and add it to the bill", "Get the customer's OK on a new price", "Skip it"], 1),
            ("When do you confirm a job?", ["The day before", "Never", "After it's done"], 0)]),
        "questions": ["What areas do you serve, and do you charge a trip fee?", "Do you offer emergency or after-hours service, and what does it cost?",
                      "What warranty do you give on your work?", "How do customers book a visit?"],
        "quote": [("Service call", 1, 95.0), ("Labor (per hour)", 2, 85.0), ("Parts and materials", 1, 0.0)],
        "ask": ["How much is it to fix a leaking water heater?", "Can someone come out today? My AC stopped working.",
                "Do you charge to give an estimate?"],
    },
    "cleaning": {
        "name": "Cleaning service", "icon": "sparkle",
        "rules": ["Confirm every booking the day before.", "Report anything broken or damaged to the customer the same day.",
                  "Never use a new cleaning product on a surface without testing a small spot first.",
                  "Lock up and set the alarm exactly as the customer asked."],
        "module": _mod("A great clean, every time", [
            "Follow the customer's checklist, then walk through each room before leaving.",
            "Test new products on a small hidden spot first.",
            "Tell the customer the same day if anything was broken or damaged.",
            "Leave the home secured the way the customer asked.",
        ], [("You chip a vase while cleaning. What do you do?",
             ["Hide it", "Tell the customer the same day", "Wait to see if they notice"], 1),
            ("Before using a new product on a counter you should...", ["Test a small hidden spot", "Use it everywhere", "Skip that counter"], 0)]),
        "questions": ["What's included in a standard clean versus a deep clean?", "How do you price: by the hour, the room or the home size?",
                      "Do customers need to be home, and how do you handle keys?", "What's your policy if a customer isn't happy with a clean?"],
        "quote": [("Standard clean (2 bed, 1 bath)", 1, 120.0), ("Deep clean add-on", 1, 60.0), ("Inside fridge and oven", 1, 35.0)],
        "ask": ["How much for a deep clean of a 3 bedroom house?", "Do you bring your own supplies?", "Can I book every two weeks?"],
    },
    "salon": {
        "name": "Salon, spa or barbershop", "icon": "heart",
        "rules": ["Confirm every appointment the day before.", "Ask about allergies before any new color or skin treatment.",
                  "Clean and disinfect tools between every client.", "Late cancellations follow the posted cancellation policy."],
        "module": _mod("The client experience", [
            "Greet every client by name and offer them a drink.",
            "Ask what they want, then repeat it back before starting.",
            "Ask about allergies before any new color or treatment.",
            "Book their next visit before they leave.",
        ], [("Before a new color treatment you must...", ["Ask about allergies", "Start right away", "Ask for payment"], 0),
            ("When is the best time to book the next visit?", ["Before they leave", "Next month", "Never"], 0)]),
        "questions": ["What's your cancellation and no-show policy?", "Which services do you offer, and how long does each take?",
                      "Do you sell gift cards or memberships?", "How do clients book?"],
        "quote": [("Cut and style", 1, 55.0), ("Color", 1, 90.0), ("Treatment add-on", 1, 25.0)],
        "ask": ["Do you have anything open this Saturday?", "How much is balayage?", "What happens if I need to cancel?"],
    },
    "food": {
        "name": "Restaurant, cafe or bakery", "icon": "chat",
        "rules": ["Ask about food allergies on every order and write them on the ticket.",
                  "Wash hands and change gloves between handling raw food and ready-to-eat food.",
                  "Label and date everything that goes into the fridge.",
                  "Custom and large orders need a deposit before we start."],
        "module": _mod("Food safety and orders", [
            "Ask about allergies on every order and mark them clearly.",
            "Label and date everything in the fridge; first in, first out.",
            "Wash hands and change gloves between raw and ready-to-eat food.",
            "Large or custom orders need a deposit and a written pickup time.",
        ], [("A customer mentions a nut allergy. What do you do?",
             ["Mark it clearly on the order", "Nothing, it's their problem", "Remove nuts if it's easy"], 0),
            ("What goes on everything in the fridge?", ["A label and date", "Nothing", "The price"], 0)]),
        "questions": ["How much notice do you need for custom or large orders, and what deposit?", "Do you deliver or cater?",
                      "Which items are gluten-free, vegan or nut-free?", "What are your busiest times?"],
        "quote": [("Catering tray (serves 10)", 2, 65.0), ("Custom cake", 1, 85.0), ("Delivery", 1, 15.0)],
        "ask": ["Can I order a birthday cake for Saturday?", "Do you have gluten-free options?", "Do you cater for 30 people?"],
    },
    "retail": {
        "name": "Shop or online store", "icon": "grid",
        "rules": ["Follow the return policy exactly; ask a manager about any exception.",
                  "Never share a customer's order or payment details over the phone without checking who they are.",
                  "Check stock before promising a delivery date.",
                  "Log every refund with the reason."],
        "module": _mod("Sales and returns", [
            "Greet every customer within a minute of them coming in or messaging.",
            "Check stock before promising a date.",
            "Returns follow the posted policy; exceptions go to a manager.",
            "Log every refund with its reason.",
        ], [("A customer wants to return something past the return window. What do you do?",
             ["Refund it anyway", "Ask a manager about an exception", "Refuse and hang up"], 1),
            ("Before promising a delivery date you should...", ["Check stock", "Guess", "Promise tomorrow"], 0)]),
        "questions": ["What's your return and exchange policy?", "How long does shipping take, and what does it cost?",
                      "Do you price match or run regular sales?", "How do customers track an order?"],
        "quote": [("Product", 1, 0.0), ("Shipping", 1, 9.99), ("Gift wrap", 1, 5.0)],
        "ask": ["Where's my order?", "Can I return this if it doesn't fit?", "Do you have this in a bigger size?"],
    },
    "agency": {
        "name": "Marketing, design or agency", "icon": "chart",
        "rules": ["Every project starts with a signed proposal and a deposit.",
                  "Send clients a progress update at least once a week.",
                  "Never post or send anything for a client without their written approval.",
                  "Extra work outside the proposal gets a written change order first."],
        "module": _mod("Working with clients", [
            "Every project starts with a signed proposal and a deposit.",
            "Clients get a short update every week, even when nothing changed.",
            "Nothing goes live without the client's written approval.",
            "Work outside the proposal needs a written change order and price first.",
        ], [("A client asks for something that isn't in the proposal. What first?",
             ["Just do it", "Send a change order with a price", "Ignore it"], 1),
            ("How often do clients get an update?", ["At least weekly", "At the end", "When they ask"], 0)]),
        "questions": ["What packages or plans do you offer, and what's in each?", "How long does a typical project take?",
                      "What do you need from a new client to get started?", "How do you report results?"],
        "quote": [("Setup and onboarding", 1, 500.0), ("Monthly plan", 1, 999.0), ("Extra design work (per hour)", 1, 75.0)],
        "ask": ["How much does it cost to get started?", "How fast can you set it up?", "What results can I expect in the first month?"],
    },
    "realestate": {
        "name": "Real estate", "icon": "home",
        "rules": ["Reply to every new lead within one hour during business hours.",
                  "Never share a client's offer or finances with the other side.",
                  "Confirm every showing with the listing agent and the client.",
                  "All offers and contracts are reviewed by the broker before sending."],
        "module": _mod("Leads and showings", [
            "New leads get a reply within one hour during business hours.",
            "Confirm every showing with both the listing agent and the client.",
            "A client's offer and finances stay private.",
            "Offers and contracts are checked by the broker before they go out.",
        ], [("How fast should a new lead get a reply?", ["Within an hour", "Within a week", "Only if they call"], 0),
            ("Who checks offers before they go out?", ["The broker", "Nobody", "The other agent"], 0)]),
        "questions": ["Which areas and price ranges do you focus on?", "What's your commission and what's included?",
                      "How do buyers and sellers get started with you?", "Which lenders, inspectors and title companies do you work with?"],
        "quote": [("Listing photography", 1, 250.0), ("Staging consultation", 1, 150.0), ("Marketing package", 1, 300.0)],
        "ask": ["Can I see the house on Oak Street this weekend?", "What's my home worth?", "How does buying a first home work?"],
    },
    "construction": {
        "name": "Construction or remodeling", "icon": "settings",
        "rules": ["Every job has a signed contract and a deposit before work starts.",
                  "Hard hats and safety glasses on every site, every time.",
                  "Changes to the plan need a signed change order with the new price.",
                  "Send the client a photo update at the end of every work day."],
        "module": _mod("Safety and changes", [
            "Wear safety gear on every site, every time.",
            "Every change to the plan needs a signed change order with the new price.",
            "Send the client a photo update at the end of each day.",
            "Keep the site tidy and safe when you leave.",
        ], [("The client asks to move a wall. What do you need first?",
             ["A signed change order with the price", "Nothing, just do it", "A text message"], 0),
            ("When do clients get a photo update?", ["End of every work day", "Only at the end", "Never"], 0)]),
        "questions": ["What kinds of projects do you take on, and what's your minimum job size?", "How do you handle permits?",
                      "What's your payment schedule?", "What warranty do you give?"],
        "quote": [("Demolition and prep", 1, 1200.0), ("Labor", 40, 65.0), ("Materials", 1, 0.0), ("Permit", 1, 250.0)],
        "ask": ["How much would a kitchen remodel cost?", "Do you pull the permits?", "When could you start?"],
    },
    "auto": {
        "name": "Auto repair or detailing", "icon": "cpu",
        "rules": ["Never do work the customer hasn't approved.", "Give every customer a written estimate before repairs.",
                  "Keep old parts for the customer unless they say not to.", "Call the customer as soon as the car is ready."],
        "module": _mod("Estimates and approvals", [
            "Every repair starts with a written estimate.",
            "Call the customer before any work that isn't on the estimate.",
            "Keep old parts for the customer unless they say not to.",
            "Call as soon as the car is ready.",
        ], [("You find another problem during a repair. What do you do?",
             ["Fix it and bill them", "Call the customer for approval first", "Ignore it"], 1),
            ("What does every repair start with?", ["A written estimate", "Payment in full", "A test drive"], 0)]),
        "questions": ["What services do you offer, and which cars do you work on?", "How do you price diagnostics?",
                      "What warranty do you give on parts and labor?", "Do you offer loaner cars or rides?"],
        "quote": [("Diagnostic", 1, 120.0), ("Labor (per hour)", 2, 110.0), ("Parts", 1, 0.0)],
        "ask": ["How much is an oil change?", "My check engine light is on. Can you look today?", "How long will the brakes take?"],
    },
    "fitness": {
        "name": "Gym, studio or coach", "icon": "activity",
        "rules": ["Every new member signs the waiver before their first session.",
                  "Check in on any member who hasn't come in for two weeks.",
                  "Never give medical advice; suggest they ask their doctor.",
                  "Clean equipment after every class."],
        "module": _mod("Members first", [
            "New members sign the waiver before their first session.",
            "Learn names and greet everyone who comes in.",
            "Don't give medical advice; suggest asking a doctor.",
            "Check in with members who haven't visited in two weeks.",
        ], [("A member asks if they should train with a knee injury.",
             ["Tell them it's fine", "Suggest they ask their doctor first", "Give them a treatment plan"], 1),
            ("What must new members do before their first session?", ["Sign the waiver", "Buy a shirt", "Nothing"], 0)]),
        "questions": ["What memberships and class packs do you offer?", "What's your freeze and cancellation policy?",
                      "Do you offer a free trial or intro deal?", "What's the class schedule?"],
        "quote": [("Monthly membership", 1, 59.0), ("Personal training session", 4, 65.0), ("Intro package", 1, 99.0)],
        "ask": ["Do you have a free trial class?", "How do I cancel my membership?", "What time is the morning class?"],
    },
    "office": {
        "name": "Professional services (law, accounting, consulting)", "icon": "doc",
        "rules": ["Never discuss a client's matter with anyone who isn't on it.",
                  "Every new client signs an engagement letter before work starts.",
                  "Track your time on each client the same day.",
                  "Don't give advice by email without a second check on anything important."],
        "module": _mod("Clients and confidentiality", [
            "A client's matter is private: only people on it may discuss it.",
            "New clients sign an engagement letter before work starts.",
            "Track time the same day it's worked.",
            "Important advice gets a second check before it goes out.",
        ], [("Someone calls asking about another client's case. What do you do?",
             ["Share the basics", "Don't discuss it", "Ask them to email"], 1),
            ("When does work for a new client start?", ["After the engagement letter is signed", "Right away", "After the first bill"], 0)]),
        "questions": ["What services do you offer, and how do you bill (hourly, flat fee, retainer)?",
                      "What do new clients need to bring or send?", "What are your deadlines in busy season?",
                      "Who handles which kinds of work?"],
        "quote": [("Consultation", 1, 150.0), ("Services (per hour)", 5, 175.0), ("Filing fees", 1, 0.0)],
        "ask": ["How much do you charge for a consultation?", "What do I need to bring to my first meeting?", "Can you help me this week?"],
    },
    "other": {
        "name": "Something else", "icon": "sparkle",
        "rules": [],
        "module": None,
        "questions": [],
        "quote": [("Service", 1, 0.0)],
        "ask": ["What do you offer?", "How much does it cost?", "How do I get started?"],
    },
}


def choices() -> list[dict]:
    return [{"key": k, "name": v["name"], "icon": v["icon"]} for k, v in INDUSTRIES.items()]


def current(db) -> str:
    return str(team.info(db).get(KEY) or "")


def kit(key: str) -> dict:
    return INDUSTRIES.get(key) or INDUSTRIES["other"]


def apply(db, key: str) -> dict:
    """Use a starter kit: its rules and training (only what isn't there yet), and its questions in the Company Brain's
    interview. Returns what was added."""
    if key not in INDUSTRIES:
        raise ValueError("Pick a type of business.")
    k = INDUSTRIES[key]
    c = team.info(db)
    c[KEY] = key
    team._save(db, c)
    added = {"rules": 0, "modules": 0, "questions": 0}
    before = len(rulebook.rules(db))
    if k["rules"] or COMMON_RULES:
        after = rulebook.add_rules(db, "\n".join(COMMON_RULES + k["rules"]))
        added["rules"] = len(after) - before
    t = rulebook.training(db)
    if not t.get("modules"):
        mods = [m for m in (k.get("module"), SERVICE_MODULE) if m]
        company = c.get("company_name") or "the company"
        t = {"title": f"Welcome to {company}", "source": "", "use_brain": True, "state": "ready", "step": "",
             "modules": [{"id": i, **m} for i, m in enumerate(mods, 1)], "at": time.time(), "built_at": time.time(),
             "starter": key}
        rulebook._save(db, training=t)
        added["modules"] = len(mods)
    s = companybrain._store(db)
    have = {d["q"] for d in s["deep_q"]}
    for i, q in enumerate(k["questions"]):
        if q not in have:
            s["deep_q"].append({"id": f"ind_{key}_{i}", "sec": companybrain.guess_section(q), "q": q})
            added["questions"] += 1
    companybrain._save(db, s)
    return added


# ------------------------------------------------------------------------------- the company setup (manager)
PROFILE_FIELDS = [  # (key, label, Company Brain section, sentence) - what customers often ask, said in the owner's words
    ("website", "Website", "overview", "Our website is {v}."),
    ("email", "Company email", "overview", "Customers can email us at {v}."),
    ("phone", "Phone", "overview", "Our phone number is {v}."),
    ("address", "Address", "overview", "We're located at {v}."),
    ("hours", "Opening hours", "overview", "Our opening hours are {v}."),
]


def profile(db) -> dict:
    c = team.info(db)
    p = dict(c.get("profile") or {})
    p.setdefault("company_name", c.get("company_name") or "")
    p.setdefault("your_name", c.get("your_name") or "")
    return p


def _clean(v, n: int = 200) -> str:
    import re
    return re.sub(r"\s+", " ", str(v or "")).strip()[:n]


def save_profile(db, data: dict) -> dict:
    """The company's details. The name fields update the company; the rest also become Company Brain facts (marked as
    from setup), so replies and quotes use the real phone number, hours and address."""
    import re

    c = team.info(db)
    if c.get("role") != "owner":
        raise ValueError("Only the manager can change the company's details.")
    p = profile(db)
    for k in ("company_name", "your_name"):
        if _clean(data.get(k), 60):
            c[k] = p[k] = _clean(data.get(k), 60)
    email = _clean(data.get("email"), 120)
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
        raise ValueError("That email address doesn't look right.")
    site = _clean(data.get("website"), 200)
    if site and not re.match(r"^https?://", site):
        site = "https://" + site
    vals = {"website": site, "email": email, "phone": _clean(data.get("phone"), 40),
            "address": _clean(data.get("address"), 200), "hours": _clean(data.get("hours"), 200)}
    for key, _, sec, sentence in PROFILE_FIELDS:
        v = vals[key]
        if v and v != p.get(key):
            try:
                companybrain.add_fact(db, sec, sentence.format(v=v), src="setup", by=c.get("your_name", ""), conf=3)
            except Exception:  # noqa: BLE001
                pass
        if key in data:
            p[key] = v
    c["profile"] = p
    team._save(db, c)
    return p


def setup_state(db) -> dict:
    """Which setup steps are done (the setup page shows a tick for each)."""
    from . import connectors

    c = team.info(db)
    p = profile(db)
    fs = companybrain.facts(db, "owner")
    web = sum(1 for f in fs if (f.get("src") or "").startswith("website"))
    try:
        conns = [x for x in connectors.status(db) if x.get("connected") and x.get("kind") != "local"]
    except Exception:  # noqa: BLE001
        conns = []
    return {"industry": c.get(KEY) or "", "profile": p, "website_facts": web,
            "research": companybrain._store(db)["research"],
            "connected": [x.get("id") for x in conns],
            "done": bool(c.get("setup_done")), "steps": {
                "industry": bool(c.get(KEY)), "details": bool(p.get("email") or p.get("phone") or p.get("hours")),
                "accounts": bool(conns), "website": web > 0, "wow": bool(c.get("setup_wow"))}}


def mark(db, what: str) -> None:
    c = team.info(db)
    c[{"done": "setup_done", "wow": "setup_wow"}.get(what, what)] = time.time()
    team._save(db, c)


async def wow(orch, db) -> dict:
    """The first two minutes: three things Roxxe can already do for this business, made from what it knows."""
    from . import aitools

    k = kit(current(db))
    q = k["ask"][0]
    reply_text, missing = "", False
    try:
        reply = await aitools.customer_reply(orch, db, q, "friendly")
        reply_text, missing = reply["text"], reply["missing"]
    except Exception:  # noqa: BLE001
        pass
    p = profile(db)
    quote = aitools.quote(db, "Sample customer", [{"what": w, "qty": n, "price": pr or 100.0} for w, n, pr in k["quote"]],
                          "This is a sample: change the lines and prices to yours.", 0, sample=True)
    mods = (rulebook.training(db).get("modules") or [])
    quiz = next((m["quiz"][0] for m in mods if m.get("quiz")), None)
    mark(db, "wow")
    return {"question": q, "reply": reply_text, "missing": missing, "quote": quote["text"], "quote_total": quote["total"],
            "quiz": quiz, "company": p.get("company_name") or ""}
