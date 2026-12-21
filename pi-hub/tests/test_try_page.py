"""A page Roxxe writes is tried out, and a fix is only kept when the page really works better."""
from test_orchestrator import FakeBackend, Recorder, _wire, run

BAD = '<html><body><button>Go</button><script>let a = 1;</script></body></html>'
GOOD = '<html><body><button id="b">Go</button><script>b.onclick = () => b.textContent = "Done";</script></body></html>'


def go(services, results, replies):
    left = list(results)
    calls = _wire(services, {("mac", "try_page"): lambda p: left.pop(0)})
    services.pc_backend = FakeBackend([[{"type": "token", "text": f"```html\n{r}\n```"}] for r in replies])
    code, note = run(services.orchestrator._try_and_fix(BAD, Recorder()))
    return code, note, calls


def page(*problems):
    return {"ok": True, "problems": list(problems), "buttons": 1}


def test_a_broken_page_is_fixed(services):
    code, note, _ = go(services, [page('pressing "Go" does nothing'), page()], [GOOD])
    assert "Done" in code and "after I fixed" in note
    assert 'pressing "Go" does nothing' in services.pc_backend.calls[0]["messages"][-1]["content"]


def test_a_fix_that_doesnt_help_is_thrown_away_and_it_says_so(services):
    code, note, _ = go(services, [page("a"), page("a", "b")], [GOOD])
    assert code == BAD and "Heads up" in note


def test_a_good_page_or_no_web_view_changes_nothing(services):
    assert go(services, [page()], [])[:2] == (BAD, "\n\n✅ I tried the page: every button does something and there are no errors.")
    assert go(services, [{"ok": False}], [])[:2] == (BAD, "")


def test_a_long_page_isnt_rewritten_but_it_says_whats_wrong(services):
    _wire(services, {("mac", "try_page"): lambda p: page("a is broken")})
    services.pc_backend = FakeBackend([])
    long = BAD + "<p>x</p>" * 600
    code, note = run(services.orchestrator._try_and_fix(long, Recorder()))
    assert code == long and "a is broken" in note and not services.pc_backend.calls


def test_the_bigger_brain_does_the_fixing(services):
    go(services, [page("a"), page()], [GOOD])
    assert services.pc_backend.calls[0]["role"] == "big"
