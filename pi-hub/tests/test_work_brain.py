"""Roxxe for Business: work writing and advice get the work brief, the right length and the right notes."""
from types import SimpleNamespace

from app import business, team, think


def test_work_requests_are_spotted():
    for t in ["write a short email to a customer saying their order is delayed two days",
              "how should I price a new catering package", "what are 3 ways to get more google reviews",
              "draft a job post for a part-time baker", "tips for handling an angry customer"]:
        assert think.is_work(t), t
    for t in ["write me a poem about cats", "what is the capital of france", "tell me a joke"]:
        assert not think.is_work(t), t
    assert think.WORK_FOLLOW.search("make it friendlier") and think.WORK_FOLLOW.search("shorter")
    assert think.style_for("work")[2] >= 300  # room for a whole email


def test_work_notes_fix_known_mistakes():
    assert "never suggest discounts" in business.work_note("how do I get more google reviews")
    assert "don't make up a final price" in business.work_note("how should I price catering")
    assert business.work_note("what's the weather") == ""


def test_the_work_brief_knows_the_company():
    p = business.WORK_PROMPT.format(name="Roxxe", company="Sweet Crumbs Bakery", who="Maya", job=" (Owner)")
    assert "Sweet Crumbs Bakery" in p and "Maya (Owner)" in p and "[new date]" in p
    assert len(p.split()) < 450  # short: read once, then remembered


def test_orchestrator_uses_the_work_brief_only_for_a_company(services):
    orch, db = services.orchestrator, services.db
    db.set_setting("business_mode", True)
    assert orch._business_prompt("Roxxe", orch._personality_text()) == ""  # no company yet: the usual Roxxe
    team.setup_owner(db, "Sweet Crumbs Bakery", "Maya Lopez")
    brief = orch._business_prompt("Roxxe", orch._personality_text())
    assert "Sweet Crumbs Bakery" in brief and "Maya Lopez" in brief
    assert "Sweet Crumbs Bakery" in orch._lean_system()
    assert orch._work_route("write an email to a customer about a late order", "chat", 7) == "work"
    assert orch._work_route("make it shorter", "chat", 7) == "work"   # right after a work piece
    assert orch._work_route("make it shorter", "chat", 8) == "chat"   # another chat: not about a work piece
    assert orch._work_route("what's the capital of france", "fact", 7) == "fact"
    db.set_setting("business_mode", False)
    assert orch._business_prompt("Roxxe", orch._personality_text()) == ""


def test_every_roxxe_follows_the_company_rules(services):
    from app import hub

    db = services.db
    db.set_setting("business_mode", True)
    team.setup_owner(db, "Sweet Crumbs", "Maya Lopez")
    hub.act(db, "owner", {"action": "rules", "text": "Never promise refunds. Sign emails: The Sweet Crumbs team."})
    brief = services.orchestrator._business_prompt("Roxxe", services.orchestrator._personality_text())
    assert "Company rules from Sweet Crumbs" in brief and "Never promise refunds" in brief
