"""Staff questions about four made-up companies: the right fact, and never a confident wrong one (companyfind.py)."""
import asyncio

import pytest

from app import companybrain as cb, companyfind, team

CLEANING = (
    ['A standard clean costs $120.',
     'A deep clean costs $240 and takes about four hours.',
     'A move-out clean costs $310.',
     'Inside-oven cleaning is a $35 add-on.',
     'Customers can cancel free of charge up to 24 hours before the visit. After that there is a $50 fee.',
     "If a customer isn't happy, we come back and re-clean the area for free within 48 hours.",
     'Bright Nest Cleaning is a home cleaning company in Duluth, Minnesota.',
     'We are open Monday to Saturday, 8am to 6pm.',
     'We bring our own supplies, and they are safe for pets.',
     'We do not clean the outside of windows.',
     'We take cards and bank transfer, not cash.',
     'Maya Lopez is the owner. Text Maya for anything urgent.'],
    [('how much is a deep clean?', [1]),
     ("a customer wants to cancel tomorrow morning's clean, what do I tell them", [4]),
     ('do we clean windows', [9]),
     ('what if someone isnt happy with the clean', [5]),
     ('are you open sundays', [7]),
     ('can they pay cash', [10]),
     ('how much is carpet cleaning', []),
     ('whats the price for a move out clean plus the oven', [2, 3]),
     ('is it ok if they have a dog', [8]),
     ('how long does a deep clean take', [1]),
     ('what time do we close', [7]),
     ('where are we based', [6]),
     ('who do i contact in an emergency', [11]),
     ('do they need to have a vacuum for us', [8]),
     ('customer says her kitchen still looks dirty', [5]),
     ('do we do gutters', []),
     ('how many people are on a crew', []),
     ('whats our regular price', [0]),
     ('does venmo work', []),
     ('what does it cost to cancel late', [4])],
)
PLUMBING = (
    ['The call-out fee is $89 and includes the first 30 minutes.',
     'After the first 30 minutes, labor is $110 per hour.',
     'Water heater installation starts at $1,450, including removing the old one.',
     'We offer 24/7 emergency service. Nights and weekends add a $75 surcharge.',
     'We serve Hennepin and Ramsey counties.',
     'All work has a one-year warranty on labor.',
     'Payment is due on the day of the job. We offer financing on jobs over $1,000.',
     'We are licensed and insured, license PC-4471.',
     'Seniors and veterans get 10% off labor.',
     'Dana handles scheduling. Her extension is 12.',
     "We don't work on septic systems."],
    [('how much to come out and take a look', [0]),
     ('whats the hourly rate', [1]),
     ('can someone come out tonight at 11', [3]),
     ('do we go to anoka county', []),
     ('how much for a new water heater', [2]),
     ('is there a guarantee on the work', [5]),
     ('can the customer pay later', [6]),
     ('are we insured', [7]),
     ('customer is a retired marine, any discount?', [8]),
     ('who do i call to move an appointment', [9]),
     ('do we fix septic tanks', [10]),
     ('how much is a toilet replacement', []),
     ('what counties do we cover', [4]),
     ('do you haul away the old water heater', [2]),
     ('whats the weekend fee', [3]),
     ('do we do payment plans', [6]),
     ('what brand of water heater do we install', []),
     ('how long is the warranty on parts', []),
     ('whats our license number', [7]),
     ('do we give free estimates', [])],
)
BAKERY = (
    ["We're open Tuesday to Sunday, 7am to 3pm. Closed Mondays.",
     "Custom cakes start at $65 and need five days' notice.",
     'A 50% deposit is due when a custom cake is ordered.',
     'Croissants are $4.25 each.',
     'We have gluten-free muffins every day, but our kitchen is not nut-free.',
     'Delivery is $15 within 10 miles, and free over $150.',
     'Priya runs the front counter. Ben is the head baker.',
     'If an order is wrong, remake it free and tell Priya.',
     'Unlock at 6:15, start the ovens first, then the coffee.',
     "We're at 212 Main Street, next to the library.",
     'Drip coffee is $3 and lattes are $5.',
     'Staff get one free drink per shift.',
     "Call Ben at least two hours before your shift if you're sick."],
    [('are we open on monday', [0]),
     ('how much notice for a birthday cake', [1]),
     ('how much is a custom cake', [1]),
     ('do they have to pay a deposit', [2]),
     ('price of a croissant', [3]),
     ('do we have anything gluten free', [4]),
     ('is it safe for someone with a nut allergy', [4]),
     ('how much is delivery', [5]),
     ("who's the head baker", [6]),
     ('someone got the wrong order what do i do', [7]),
     ('what do i do first in the morning', [8]),
     ('where are we', [9]),
     ('how much is a latte and a croissant', [3, 10]),
     ('do i get free coffee', [11]),
     ("i'm sick today who do i call", [12]),
     ('do we sell bagels', []),
     ('how much is a wedding cake tasting', []),
     ("what's the wifi password", []),
     ('do we cater', []),
     ('what time do i unlock', [8])],
)
LANDSCAPING = (
    ['Weekly mowing is $55 per visit for yards up to a quarter acre.',
     'Spring cleanup is $280 on average.',
     'Mulch installation is $95 per cubic yard.',
     'We plow driveways from November to March for $60 per visit.',
     'If it rains, we move the visit to the next dry day.',
     'We bill monthly by email, and payment is due within 15 days.',
     'Gates must be left unlocked, or give us the code.',
     'Pets need to be inside while we work.',
     'Luis leads crew one and Tasha leads crew two.',
     'New customers get 15% off their first month.',
     'We work in Rochester and Byron.',
     "We don't remove trees over 15 feet.",
     'Check the oil and blades before every job.',
     'Report any damage to Luis the same day, with photos.'],
    [('how much to mow a lawn', [0]),
     ('whats spring clean up cost', [1]),
     ('do we do snow', [3]),
     ('what happens if its raining', [4]),
     ('when is payment due', [5]),
     ('the gate is locked what now', [6]),
     ('does the dog need to be inside', [7]),
     ('who leads crew 2', [8]),
     ('any discount for a new customer', [9]),
     ('do we work in rochester', [10]),
     ('do we work in winona', []),
     ('can we cut down a big tree', [11]),
     ('i broke a sprinkler head', []),
     ('what should i check before a job', [12]),
     ('how much is fertilizer', []),
     ('i damaged a fence who do i tell', [13]),
     ('how much for mulch', [2]),
     ('how much for mulch and a spring cleanup', [1, 2]),
     ('do we install sprinklers', []),
     ('how do customers get their bill', [5])],
)


@pytest.mark.parametrize("company", [CLEANING, PLUMBING, BAKERY, LANDSCAPING])
def test_staff_questions(company):
    texts, asked = company
    fs = [{"id": i, "text": t, "conf": 3} for i, t in enumerate(texts)]
    right = 0
    for q, want in asked:
        level, got = companyfind.find(fs, q)
        ids = {f["id"] for f in got}
        if level == "sure":
            assert want and set(want) <= ids, f"confidently wrong: {q!r} -> {[f['text'] for f in got]}"
        right += (level == "sure" and set(want) <= ids) if want else level != "sure"
    assert right >= 0.75 * len(asked), f"only {right} of {len(asked)}"


def test_prices_asked_together_are_added_up():
    fs = [{"text": t} for t in CLEANING[0]]
    q = "how much is a move out clean plus the oven?"
    assert companyfind.total(q, companyfind.find(fs, q)[1]) == "$345"


class _Orch:
    def __init__(self, db):
        self.deps = type("D", (), {"db": db})


@pytest.mark.parametrize("q", ["how long do i boil an egg?", "how do i cancel netflix", "is costco open today", "what's 15% of 80",
                               "who is the president", "why is the sky blue", "can you clean up my desktop", "how do i pay my taxes",
                               "how much should i tip", "do dogs dream", "what should i do today"])
def test_ordinary_questions_go_to_the_ai(tmp_path, q):
    from app.db import Database

    for texts, _ in (CLEANING, LANDSCAPING):
        db = Database(tmp_path / f"{len(texts)}.db", "ab" * 32)
        db.set_setting("business_mode", True)
        if not team.info(db).get("role"):
            team.setup_owner(db, "Bright Nest Cleaning", "Maya")
            for t in texts:
                cb.add_fact(db, "", t)
        assert asyncio.run(cb.ask(_Orch(db), q, 1)) is None


def test_an_allergy_question_shows_what_the_company_said(tmp_path):
    from app.db import Database

    db = Database(tmp_path / "b.db", "ab" * 32)
    db.set_setting("business_mode", True)
    team.setup_owner(db, "Sweet Crumbs", "Maya")
    for t in BAKERY[0]:
        cb.add_fact(db, "", t)
    r = asyncio.run(cb.ask(_Orch(db), "is it safe for someone with a nut allergy", 1))
    assert "not nut-free" in r and "not certain" in r
