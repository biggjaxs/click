"""Pages Roxxe writes are really opened and their buttons pressed, so a broken one is noticed before you see it."""
import asyncio

import pytest

from companion import pagecheck

PAGE = '<body><p id="n">0</p><button id="b">Count</button><script>{}</script>'


@pytest.mark.parametrize("js,problem", [
    ("let x=0;b.onclick=()=>{x++;n.textContent=x}", None),
    ("let h,x=100;b.onclick=()=>{clearInterval(h);h=setInterval(()=>{n.textContent=--x},1000)}", None),  # slow to show
    ("const x=0;b.onclick=()=>{x++;n.textContent=x}", "constant"),
    ("let x=0;b.onclick=()=>{x++}", "does nothing"),
    ("b.onclick=()=>{n.textContent=parseFloat('-')*2}", "NaN"),
    ("document.getElementById('gone').onclick=()=>{}", "when the page opens"),
])
def test_presses_the_buttons(js, problem):
    res = asyncio.run(pagecheck.check(PAGE.format(js)))
    if not res["ok"]:
        pytest.skip("no web view on this computer")
    assert res["buttons"] == 1
    assert (not res["problems"]) if problem is None else any(problem in p for p in res["problems"]), res


def test_stop_or_clear_doing_nothing_at_first_is_fine():
    assert pagecheck.problems({"dead": ["Stop", "Clear all"], "errs": [], "onload": []}) == []
    assert "freezes" in pagecheck.problems({"frozen": True})[0]


def test_every_request_from_the_hub_is_run_the_right_way():
    """Marked "blocking" but written async (or the other way round), it quietly never runs. That's how the page test was
    skipped in the real app while its own tests passed."""
    import inspect

    from companion.app import App
    from companion.server import ROUTES

    wrong = [k for k, (_, name, blocking) in ROUTES.items()
             if hasattr(App, name) and inspect.iscoroutinefunction(getattr(App, name)) == blocking]
    assert not wrong and hasattr(App, "mac_try_page")


def test_a_page_that_works_it_out_as_you_type_isnt_called_broken():
    page = ('<input type="number" id="a"><b id="n">-</b><button id="b">Calculate</button><script>'
            "const f=()=>{n.textContent=a.value*2};a.addEventListener('input',f);%s</script>")
    good, dead = (asyncio.run(pagecheck.check(page % js)) for js in ("b.onclick=f", "b.onclick=()=>{}"))
    if not good["ok"]:
        pytest.skip("no web view on this computer")
    assert not good["problems"] and "does nothing" in dead["problems"][0]
