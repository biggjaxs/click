"""Studying a company: the whole website, exact business details, documents, gentle background reading, deeper questions."""
import asyncio
import http.server
import json
import threading
import time
from types import SimpleNamespace

import httpx
import pytest

from app import companybrain as cb, companystudy as cs, quiet, team

LD = {"@context": "https://schema.org", "@type": "Bakery", "name": "Sweet Crumbs", "telephone": "+1 512 555 0100",
      "address": {"@type": "PostalAddress", "streetAddress": "12 Oak St", "addressLocality": "Austin", "addressRegion": "TX"},
      "openingHoursSpecification": [{"dayOfWeek": ["Tuesday", "Saturday"], "opens": "07:00", "closes": "18:00"}]}
FAQ = {"@type": "FAQPage", "mainEntity": [{"@type": "Question", "name": "Do you refund cakes?",
                                           "acceptedAnswer": {"@type": "Answer", "text": "<p>Yes, within 7 days.</p>"}}]}


def site():
    pages = {"/": f'<script type="application/ld+json">{json.dumps(LD)}</script><a href="/about">About</a>'
                  '<a href="/cart">Cart</a><a href="https://other.example/x">x</a><p>Fresh bread daily.</p>',
             "/about": '<a href="/story/deep">More</a><p>We are a family bakery founded in 2015 in Austin.</p>',
             "/story/deep": "<p>Our wedding cakes cost $300 and need five days of notice.</p>",
             "/faq": f'<script type="application/ld+json">{json.dumps(FAQ)}</script><p>Questions</p>',
             "/private/x": "<p>secret page</p>", "/cart": "<p>cart</p>",
             "/robots.txt": "User-agent: *\nDisallow: /private/", }

    class H(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            body = pages.get(self.path)
            if self.path == "/sitemap.xml":
                base = f"http://127.0.0.1:{self.server.server_port}"
                body = f"<urlset><loc>{base}/faq</loc><loc>{base}/private/x</loc></urlset>"
            self.send_response(200 if body else 404)
            self.send_header("content-type", "text/plain" if self.path.endswith(".txt") else "text/html")
            self.end_headers()
            self.wfile.write((body or "").encode())

        def log_message(self, *a):
            pass
    srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv, pages


class Orch:
    def __init__(self, db, reply=""):
        self.deps = SimpleNamespace(db=db, link=SimpleNamespace(connected=True))
        self.reply, self.spawned, self.slow = reply, [], 0

    async def _small_model(self, prompt, n=300, role="medium", fmt=None, show=None):
        await asyncio.sleep(self.slow)
        return self.reply

    async def _wait_model(self, coro, seconds):
        return await coro

    def _spawn(self, coro):
        self.spawned.append(coro)


@pytest.fixture
def db(tmp_path):
    from app.db import Database

    d = Database(tmp_path / "o.db", "ab" * 32)
    d.set_setting("business_mode", True)
    team.setup_owner(d, "Sweet Crumbs", "Maya Lopez")
    return d


def texts(db):
    return [f["text"] for f in cb.facts(db)]


def _study(orch, url):
    async def go():
        async with httpx.AsyncClient(follow_redirects=True) as c:
            return await cs.website(orch, c, url, lambda **k: None)
    return asyncio.run(go())


def test_reads_the_whole_site_exactly_and_only_what_changed_next_time(db):
    srv, pages = site()
    url = f"http://127.0.0.1:{srv.server_port}/"
    orch = Orch(db)
    n, added, changed = _study(orch, url)
    assert n == 4 and "private/x" not in changed and "cart" not in changed  # home, about, story/deep, faq
    t = " | ".join(texts(db))
    assert "Address: 12 Oak St, Austin, TX" in t and "Tuesday, Saturday 07:00 to 18:00" in t and "512 555 0100" in t
    assert "Do you refund cakes? Yes, within 7 days." in t and "wedding cakes cost $300" in t
    assert _study(orch, url)[2] == []  # nothing changed: nothing re-read
    pages["/story/deep"] = "<p>Our wedding cakes cost $350 and need five days of notice.</p>"
    assert _study(orch, url)[2] == ["story/deep"]
    t = " | ".join(texts(db))
    assert "$350" in t and "$300" not in t and not cb.view(db)["conflicts"]
    srv.shutdown()


def test_long_texts_are_read_to_the_end():
    text = ". ".join(f"Sentence number {i} about the shop" for i in range(1500))
    parts = cs.chunks(text)
    assert len(parts) > 10 and all(len(p) <= cs.CHUNK for p in parts) and "number 1499" in parts[-1]
    assert sum(p.count("Sentence") for p in parts) == 1500


def test_documents_stay_private_unless_shared(db):
    r = cs.add_document(db, "staff policy.txt", b"Employees must call the manager two hours before a shift when sick.")
    assert r["ok"] and r["facts"] == 1
    assert cb.search(db, "who do I call when I'm sick?") and not cb.search(db, "call when sick", viewer="employee")
    assert cs.add_document(db, "staff policy.txt", b"Employees must call the manager two hours before a shift when sick.").get("again")
    cs.add_document(db, "staff policy.txt", b"Employees must call the manager three hours before a shift when sick.", share=True)
    assert [f["text"] for f in cb.facts(db, "employee")] == ["Employees must call the manager three hours before a shift when sick."]
    assert not cs.add_document(db, "scan.pdf", b"not a pdf")["ok"]


def test_background_reading_is_gentle(db, monkeypatch):
    orch = Orch(db, json.dumps({"facts": [{"section": "offer", "fact": "Sweet Crumbs sells sourdough bread."}]}))
    cs.enqueue(db, "website: about", "We bake sourdough bread every single morning for the whole neighborhood of Austin.")
    now = time.time()
    monkeypatch.setattr(quiet, "calm", lambda: True)
    assert cs.due(orch, now) is None  # hot Mac, a call, or nobody there
    monkeypatch.setattr(quiet, "calm", lambda: False)
    orch._last_question = now - 5
    assert cs.due(orch, now) is None  # just asked something: the next question may be coming
    orch._last_question = 0
    assert cs.due(orch, now) == "read"
    assert asyncio.run(cs.step(orch)) == "read"
    assert "Sweet Crumbs sells sourdough bread." in texts(db) and cs.status(db)["queue"] == 0
    assert cs.due(orch, time.time() + 10) is None  # one piece every few minutes at most


def test_clean_facts_replace_the_rough_sentences(db):
    cs.add_document(db, "menu.txt", b"Our sourdough bread costs $9 each. Our rye bread costs $8 each. Our cakes need 3 days notice.", share=True)
    assert len(texts(db)) == 3
    orch = Orch(db, json.dumps({"facts": [{"section": "offer", "fact": "Our sourdough bread costs $9."},
                                          {"section": "offer", "fact": "Our rye bread costs $8."},
                                          {"section": "process", "fact": "Our wedding cakes are free on 9 May."}]}))
    assert asyncio.run(cs.read_next(orch)) is True
    assert sorted(texts(db)) == ["Our cakes need 3 days notice.", "Our rye bread costs $8 each.", "Our sourdough bread costs $9 each."]  # nothing invented, nothing lost


def test_the_ai_cant_add_things_and_the_profile_is_only_facts(db):
    src = "Cakes can be returned within 2 days. If a cake is damaged in delivery, call Maya first."
    assert cb.grounded("Cakes can be returned within 2 days.", src)
    assert not cb.grounded("Cakes can be returned within 14 days.", src)
    assert not cb.grounded("If a cake is damaged, call Priya first.", src)
    assert not cb.grounded("We offer a wide range of premium pastries and catering.", src)
    assert cs.profile(db) is None
    for i, w in enumerate("cakes scones coffee parking gloves receipts deposits allergies".split()):
        cb.add_fact(db, "policies" if i % 2 else "offer", f"About {w}: ask the manager.")
    cb.add_fact(db, "money", "Our margin is 40 percent.")
    p = cb.view(db)["profile"]
    assert [x["title"] for x in p["parts"]] == ["What we do", "Rules that matter"] and "margin" not in str(p)


def test_a_question_stops_background_reading_at_once(db):
    orch = Orch(db, "{}")
    orch.slow = 30
    cs.enqueue(db, "website: about", "We bake sourdough bread every single morning for the whole neighborhood of Austin.")

    async def go():
        t = asyncio.ensure_future(cs.read_next(orch))
        await asyncio.sleep(0.05)
        orch._answering = 1
        return await asyncio.wait_for(t, 2)
    assert asyncio.run(go()) is None and cs.status(db)["queue"] == 1


def test_the_talk_asks_team_questions_follows_up_and_goes_deeper(db):
    orch = Orch(db)

    async def noop(ev):
        pass

    def say(t):
        return asyncio.run(cb.handle(orch, t, 1, noop))
    cb._sessions.clear()
    cb.log_gap(db, "do we deliver on Sundays?", "Sam")
    assert "Someone on your team asked me" in say("interview me about my company")
    say("No, only Monday to Saturday.")
    assert not cb.view(db)["gaps"] and any("Monday to Saturday" in t for t in texts(db))
    s = cb._store(db)
    s["asked_q"] += [q for q in cb.Q if q != "refunds"]
    cb._save(db, s)
    cb._sessions[1].update(q="refunds")
    assert "store credit" in say("7 days")  # a short answer gets one follow-up
    assert "every question" in say("Money back with the receipt, otherwise store credit.")
    for i, t in enumerate(["We sell cakes.", "We open at 7.", "Sam runs the oven.", "Refunds need a receipt.", "Goal: a second shop."]):
        cb.add_fact(db, ["offer", "overview", "team", "policies", "goals"][i], t)
    orch.reply = json.dumps({"questions": [{"section": "team", "question": "Who runs the oven when Sam is on vacation?"},
                                           {"section": "offer", "question": "What are your opening hours?"}]})
    assert asyncio.run(cs.deep_questions(orch)) == 1  # (hours: already asked)
    assert "when Sam is on vacation" in say("interview me about my company")
    say("Lena does.")
    assert any("Lena does" in t for t in texts(db))
    cb._sessions.clear()
    for c in orch.spawned:
        c.close()


def test_web_leads_and_same_meaning_words(db):
    cb.add_fact(db, "customers", "Online (yelp.com): great cakes at Sweet Crumbs", src="web: yelp.com", conf=1, hold=True)
    assert not cb.facts(db, "employee")
    lead = cb.view(db)["leads"][0]
    cb.confirm_fact(db, lead["id"])
    assert cb.facts(db, "employee") and not cb.view(db)["leads"]
    cb.add_fact(db, "offer", "Cupcakes cost $4 each.")
    assert cb.search(db, "what is the price of a cupcake?")[0][1]["text"] == "Cupcakes cost $4 each."
    cb.add_fact(db, "team", "Call Priya with staff problems.")
    assert "Priya" in cb.search(db, "phone for employee trouble")[0][1]["text"]


def test_ordinary_questions_never_load_the_math_engine():
    import subprocess
    import sys

    code = ("import sys; from app import mathsolve as m; assert m.solve('how do I add up a column in Excel?') is None; "
            "assert 'sympy' not in sys.modules; assert m.solve('derivative of x^2')")
    assert subprocess.run([sys.executable, "-c", code]).returncode == 0


def test_private_answers_stay_private_when_tidied(db):
    raw = cb.add_answer(db, "margins", "We mark up our cakes three times what the ingredients cost us")
    orch = Orch(db, json.dumps({"facts": [{"section": "offer", "fact": "Cakes are marked up three times what the ingredients cost."},
                                          {"section": "offer", "fact": "Customers love the premium taste of Paris."}]}))
    asyncio.run(cb.refine(orch, "We mark up our cakes three times what the ingredients cost us", replace=[raw[0]["id"]]))
    assert cb.facts(db) and all(f["sec"] == "money" for f in cb.facts(db))
    assert not cb.facts(db, "employee")


def test_a_blocked_documents_folder_never_holds_up_a_message(monkeypatch):
    from app import plugins

    gate = threading.Event()
    monkeypatch.setattr(plugins, "_known", None)
    monkeypatch.setattr(plugins, "_reader", None)
    real = plugins.load
    calls = []
    monkeypatch.setattr(plugins, "load", lambda folder=None: (calls.append(1), gate.wait(10), real(folder))[2])
    t = time.monotonic()
    for _ in range(3):
        assert asyncio.run(plugins.current(0.05))  # the built-in ones
    assert time.monotonic() - t < 1 and len(calls) == 1  # one stuck read, not one per message
    gate.set()
    assert asyncio.run(plugins.current(5))
