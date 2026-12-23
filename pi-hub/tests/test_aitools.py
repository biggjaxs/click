import asyncio
import datetime as dt

from app import aitools


class _Orch:
    def __init__(self, out="Hi Maria, thanks for reaching out!"):
        self.out, self.prompts = out, []

    async def _small_model(self, prompt, n=300, role="medium", fmt=None, show=None):
        self.prompts.append(prompt)
        return self.out


def test_receipt_reading():
    text = """HOME DEPOT #4521
1200 Main St
Tel 555-123-4567
12/18/2026  10:42 AM
2x4 LUMBER        3 @ 4.98     14.94
SCREWS                          8.47
SUBTOTAL                       23.41
SALES TAX 8.25%                 1.93
TOTAL                         $25.34
VISA ****1234                  25.34
Thank you for shopping"""
    r = aitools.parse_receipt(text)
    assert r == {"store": "HOME DEPOT #4521", "date": "2026-12-18", "total": 25.34, "tax": 1.93, "category": "Supplies"}
    r = aitools.parse_receipt("Joe's Grill\nDec 3, 2026\nBurger 12.00\nTotal 14.50")
    assert (r["store"], r["date"], r["total"], r["category"]) == ("Joe's Grill", "2026-12-03", 14.5, "Meals")


def test_receipt_spreadsheet(tmp_path, monkeypatch):
    monkeypatch.setattr(aitools, "FOLDER", tmp_path)
    aitools.save_receipt({"date": dt.date.today().isoformat(), "store": "Shell", "total": "40.10", "tax": "0", "category": "Fuel"})
    aitools.save_receipt({"date": "2020-01-01", "store": "Old", "total": "5", "category": "Other"})
    s = aitools.receipts_summary()
    assert s["count"] == 2 and s["total"] == 45.1 and s["month"] == 40.1
    assert (tmp_path / "Receipts.csv").read_text().startswith("Date,Store,Category,Total,Tax,Added")


def test_quote(db, tmp_path, monkeypatch):
    monkeypatch.setattr(aitools, "FOLDER", tmp_path)
    r = aitools.quote(db, "Maria Lopez", [{"what": "Labor", "qty": 6, "price": 80}, {"what": "Parts", "price": "120"},
                                          {"what": "", "price": 5}], "Can start Monday.", tax=8.25)
    assert r["total"] == round(600 * 1.0825, 2) and r["number"].endswith("-001")
    assert "Labor: 6 x $80.00 = $480.00" in r["text"] and "Total: $649.50" in r["text"]
    assert (tmp_path / "Quotes").exists() and r["path"].endswith(".html")
    assert aitools.quote(db, "", [{"what": "x", "price": 1}])["number"].endswith("-002")
    try:
        aitools.quote(db, "x", [])
        raise AssertionError("should refuse an empty quote")
    except ValueError:
        pass


def test_voice_notes_to_tasks():
    t = aitools.tasks_from("Um so I need to call Sam tomorrow, and also order more flyers. Remember to send the "
                           "Tidewell invoice by Friday. The weather was nice today.")
    assert [x["title"] for x in t] == ["Call Sam tomorrow", "Order more flyers", "Send the Tidewell invoice by Friday"]
    assert [x["when"] for x in t] == ["tomorrow", "", "by friday"]
    assert aitools.tasks_from("The weather is nice and lunch was good.") == []
    assert aitools._due("tomorrow").date() == dt.date.today() + dt.timedelta(days=1)
    assert aitools._due("by friday").weekday() == 4 and aitools._due("") is None


def test_meeting_times():
    now = dt.datetime(2026, 12, 21, 8, 0)  # a Monday
    events = [{"title": "Standup", "start": "2026-12-21T09:00:00"}, {"title": "Holiday", "start": "2026-12-22T00:00:00", "all_day": True}]
    s = aitools.free_slots(events, 30, 5, now=now)
    assert s[0] == dt.datetime(2026, 12, 21, 10, 30)   # after the 9-10 meeting and 15 minutes' gap
    assert [x.date().day for x in s] == [21, 22, 23]    # one time a day
    sat = aitools.free_slots([], 30, 2, now=dt.datetime(2026, 12, 26, 8, 0))
    assert all(x.weekday() < 5 for x in sat)
    msg = aitools.meeting_message("Maria Lopez", "the kitchen job", 30, s, "Jaxon")
    assert msg.startswith("Hi Maria,") and "30-minute call about the kitchen job" in msg and "Monday, December 21 at 10:30 AM" in msg


def test_inbox_sorting():
    k = aitools.sort_email
    assert k({"from": "Maria <m@x.com>", "subject": "Quote for kitchen", "snippet": "Can you send me a price?"}) == "needs"
    assert k({"from": "Deals <noreply@shop.com>", "subject": "50% off today", "snippet": "Unsubscribe"}) == "junk"
    assert k({"from": "Bank", "subject": "Payment received", "snippet": "Your invoice was paid"}) == "fyi"


def test_file_search_words():
    assert aitools.search_words("the invoice from Mike last month") == ["the invoice from Mike last month", "invoice Mike", "invoice", "Mike"]
    assert aitools.kinds_for("the invoice from Mike") == "pdf" and aitools.kinds_for("logo picture") == "image"


def test_replies_use_the_company_brain(db):
    from app import companybrain
    companybrain.add_fact(db, "pricing", "A deep clean costs $150 for up to 2 bedrooms.", src="owner")
    o = _Orch()
    r = asyncio.run(aitools.customer_reply(o, db, "How much is a deep clean for my 2 bedroom place?"))
    assert r["text"].startswith("Hi Maria") and not r["missing"]
    assert "$150" in o.prompts[0] and "never make up prices" in o.prompts[0]
    r = asyncio.run(aitools.customer_reply(_Orch("Here's a draft reply:\nThanks!"), db, "Do you sell boats?"))
    assert r["missing"] and "I'll check on that" in r["text"]  # never told about boats: no AI, no guessing
    companybrain.add_fact(db, "policies", "We take cards, not cash.", src="owner")
    r = asyncio.run(aitools.customer_reply(_Orch("Yes, we clean carpets. We take cards, not cash."), db,
                                           "Do you clean carpets, and can I pay cash?"))
    assert "carpets" not in r["text"] and "I'll check on that" in r["text"] and "cards, not cash" in r["text"]
    r = asyncio.run(aitools.customer_reply(_Orch("Cancel free up to 24 hours before. You won't be charged."), db,
                                           "Can I pay by card?"))
    assert "won't be charged" not in r["text"] and "I'll confirm" in r["text"]
    r = asyncio.run(aitools.review_reply(_Orch("Thank you so much!"), db, "Terrible, late again", 1))
    assert r["text"] == "Thank you so much!"


def test_calendar_and_inbox_use_the_right_connections(db, monkeypatch):
    from app import connectors
    seen = []
    monkeypatch.setattr(connectors, "is_on", lambda d, cid: seen.append(cid) or False)

    async def no_calendar(*a, **k):
        raise connectors.ConnectError("not allowed")
    monkeypatch.setattr(connectors, "calendar_local", no_calendar)
    try:
        asyncio.run(aitools.meeting_times(db, "Maria"))
        raise AssertionError("should explain the calendar problem")
    except ValueError as e:
        assert "Automation" in str(e)

    async def mails(n):
        return [{"id": "1", "from": "Maria <m@x.com>", "subject": "Quote?", "snippet": "Can you send a price?"}]
    monkeypatch.setattr(aitools, "mail_local", mails)
    r = asyncio.run(aitools.inbox(db))
    assert r["source"] == "mail" and r["counts"]["needs"] == 1
    assert set(seen) <= set(connectors.CONNECTORS) and {"gcal", "gmail"} <= set(seen)


def test_a_rambling_voice_note_keeps_every_task_and_its_day():
    got = aitools.tasks_from("ok so um call Mrs Lee tomorrow about the oven thing, order more gloves, and uh email Dana the schedule by friday")
    assert [t["title"] for t in got] == ["Call Mrs Lee tomorrow about the oven thing", "Order more gloves", "Email Dana the schedule by friday"]
    assert [t["when"] for t in got] == ["tomorrow", "", "by friday"] and aitools._due("by friday")
    got = aitools.tasks_from("I need to buy bread and milk and also pay the rent")
    assert [t["title"] for t in got] == ["Buy bread and milk", "Pay the rent"]
