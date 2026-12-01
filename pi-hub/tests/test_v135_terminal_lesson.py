"""v1.35 Terminal lessons: show the command and what it does, wait for the person to type it, check the result.
Roxxe never types in Terminal itself."""
import asyncio

import pytest

from app import termlesson

PROMPT = "jax@Mac ~ % "


class FakeTerminal:
    """A pretend Terminal: each time the lesson looks, the next thing the 'person' typed appears."""

    def __init__(self, typed: list[tuple[str, str]], folders=("~/Desktop/RoxxePractice",)):
        self.text = "Last login: today\n" + PROMPT
        self.typed = list(typed)
        self.folders = set(folders)
        self.calls = []
        self.looks = 0

    async def request(self, service, action, payload, timeout=None, **kw):
        self.calls.append((service, action, payload))
        if (service, action) == ("mac", "terminal") and payload.get("op") == "exists":
            return {"exists": payload["path"] in self.folders}
        if (service, action) == ("mac", "terminal"):
            self.looks += 1
            if self.looks > 2 and self.looks % 2 == 1 and self.typed:
                cmd, out = self.typed.pop(0)
                self.text += cmd + "\n" + (out + "\n" if out else "") + PROMPT
            return {"running": True, "windows": 1, "rect": [100, 100, 600, 400], "busy": False, "text": self.text}
        return {"ok": True}


def _run(title_steps, term, commands=None):
    title, steps = title_steps
    said = []

    async def send(ev):
        said.append(ev.get("text", ""))

    lesson = termlesson.TerminalLesson(title, steps, term, send, asyncio.Event(), commands or [], poll=0,
                                       step_timeout=5)
    result = asyncio.run(lesson.run())
    return result, "".join(said)


@pytest.mark.parametrize("ask,title", [
    ("show me how to use the terminal", "How to use the Terminal"),
    ("how do i list my files in terminal", "How to list your files in Terminal"),
    ("how do i make a folder in terminal", "How to make a folder in Terminal"),
    ("teach me the command line", "How to use the Terminal"),
])
def test_finds_terminal_lessons(ask, title):
    assert termlesson.find(ask)[0] == title


@pytest.mark.parametrize("ask", ["how do i make a folder", "what is terminal velocity", "open terminal"])
def test_not_a_terminal_lesson(ask):
    assert termlesson.find(ask) is None


def test_make_a_folder_lesson_checks_the_folder_really_exists():
    term = FakeTerminal([("cd ~/Desktop", ""), ("mkdir RoxxePractice", ""), ("ls", "RoxxePractice  notes.txt"),
                         ("open .", "")])
    result, said = _run(termlesson.find("how do i make a folder in terminal"), term)
    assert result == "done"
    assert "`mkdir RoxxePractice`" in said and "make directory" in said  # the command and what it does
    assert ("mac", "terminal", {"op": "exists", "path": "~/Desktop/RoxxePractice"}) in term.calls
    assert "You did it" in said
    # Roxxe only looks and points: it never types or clicks in Terminal
    assert not [c for c in term.calls if c[:2] in (("cursor", "type_text"), ("cursor", "click"), ("skills", "run"),
                                                   ("cursor", "press_keys"))]


def test_a_typo_gets_explained_and_another_try():
    term = FakeTerminal([("lss", "zsh: command not found: lss"), ("ls", "Desktop  Documents")])
    steps = [dict(termlesson.STEPS["ls"], key="ls")]
    result, said = _run(("Listing", steps), term)
    assert result == "done"
    assert "typo" in said and "`ls`" in said


def test_next_skips_and_stop_ends():
    term = FakeTerminal([])
    steps = [dict(termlesson.STEPS["pwd"], key="pwd"), dict(termlesson.STEPS["ls"], key="ls")]
    result, said = _run(("Basics", steps), term, commands=["next", "stop"])
    assert result == "stopped" and "skipping" in said


def test_reads_what_was_typed():
    before = "x\n" + PROMPT
    after = before + "pwd\n/Users/jax\n" + PROMPT + "lss\nzsh: command not found: lss\n" + PROMPT
    assert termlesson.new_commands(before, after) == [("pwd", "/Users/jax", True),
                                                      ("lss", "zsh: command not found: lss", True)]


@pytest.mark.parametrize("ask,title,first", [
    ("how do i turn on dark mode", "How to turn on Dark Mode", {"app": "System Settings"}),
    ("how do i change my wallpaper", "How to change your wallpaper", {"app": "System Settings"}),
    ("show me how to empty the trash", "How to empty the Trash", {"app": "Trash"}),
    ("show me how to make a new folder", "How to make a folder", {"app": "Finder"}),
])
def test_built_in_lessons_start_by_opening_the_right_thing(ask, title, first):
    from app import guides

    t, steps = guides.find(ask)
    assert t == title
    assert all(steps[0].get(k) == v for k, v in first.items())
    assert not any(s.get("url") for s in steps)  # lessons never open things for you


def test_no_lesson_sentence_says_roxxe_instead_of_click():
    import inspect

    from app import guides, tutor

    for mod in (guides, tutor):
        assert 'f"Roxxe {' not in inspect.getsource(mod) and '"say": "Roxxe ' not in inspect.getsource(mod)
