"""Terminal lessons: typing, not clicking.

Lessons for buttons point at the button and wait for the click. In Terminal almost everything is typing, so a
Terminal lesson shows the exact command, says in plain English what it does, points at the Terminal window, and
WAITS for the person to type it and press Return. It never types for them. It reads the Terminal window to see that
the command ran (and worked: e.g. the new folder really exists), says what happened, then moves on. A typo or an
error gets a plain explanation and another try.
"""
from __future__ import annotations

import asyncio
import re
import time

_TERMINAL = re.compile(r"\b(?:terminal|command\s*line|command\s+prompt|shell|zsh|bash|cli)\b", re.I)

OPEN = {"open": True, "say": "First, open **Terminal**: press **Command (⌘) + Space**, type **Terminal**, and press "
                             "**Return**. A window with a blinking cursor appears. That's where you type commands."}

STEPS = {
    "pwd": {"cmd": "pwd", "say": "Type `pwd` and press **Return**.",
            "what": "It means *print working directory*: it shows which folder you're in right now.",
            "check": "path", "after": "That line is the folder you're in. When Terminal opens, it's your home folder."},
    "ls": {"cmd": "ls", "say": "Type `ls` and press **Return**.",
           "what": "It means *list*: it shows the files and folders in the folder you're in.",
           "check": "output", "after": "Those are the files and folders here."},
    "ls -l": {"cmd": "ls -l", "accept": r"ls\s+-[a-z]*l[a-z]*", "say": "Now type `ls -l` (that's a lowercase L) and "
              "press **Return**.", "what": "The `-l` asks for the *long* list: one per line, with the size and the "
              "date each was changed.", "check": "output", "after": "Each line is one file or folder, with its size "
                                                                   "and date."},
    "ls docs": {"cmd": "ls ~/Documents", "accept": r"ls\s+(?:~/|/Users/[^/\s]+/)?Documents/?",
                "say": "Type `ls ~/Documents` and press **Return**.",
                "what": "You can list another folder without going into it. `~` is a shortcut for your home folder.",
                "check": "output", "after": "That's what's in your Documents folder, and you didn't have to move."},
    "cd desktop": {"cmd": "cd ~/Desktop", "accept": r"cd\s+(?:~/|/Users/[^/\s]+/)?Desktop/?",
                   "say": "Type `cd ~/Desktop` and press **Return**.",
                   "what": "`cd` means *change directory*: it moves you into another folder, here your Desktop.",
                   "check": "quiet", "after": "Nothing was printed, and that's normal: `cd` works quietly. Look at the "
                                              "line where you type: it now says **Desktop**."},
    "cd up": {"cmd": "cd ..", "accept": r"cd\s+\.\./?", "say": "Type `cd ..` (cd, a space, then two dots) and press "
              "**Return**.", "what": "Two dots mean *the folder above this one*: it takes you back up one level.",
              "check": "quiet", "after": "You're back in the folder above."},
    "cd home": {"cmd": "cd", "accept": r"cd(?:\s+~/?)?", "say": "Type `cd` on its own and press **Return**.",
                "what": "`cd` with nothing after it always takes you back to your home folder.",
                "check": "quiet", "after": "You're home again."},
    "mkdir": {"cmd": "mkdir RoxxePractice", "accept": r"mkdir\s+(?:-p\s+)?(?P<name>\S+)",
              "say": "Type `mkdir RoxxePractice` and press **Return**.",
              "what": "`mkdir` means *make directory*: it makes a new folder with the name you type after it.",
              "check": "made", "after": "The folder is made. You'll see it on your Desktop."},
    "open here": {"cmd": "open .", "accept": r"open\s+\.", "say": "Type `open .` (open, a space, then a dot) and press "
                  "**Return**.", "what": "The dot means *this folder*, and `open` shows it in a Finder window.",
                  "check": "quiet", "after": "Finder opened the folder you're in. Terminal and Finder show the same "
                                             "files, just in different ways."},
    "clear": {"cmd": "clear", "say": "Last one: type `clear` and press **Return**.",
              "what": "It wipes the window clean (your files are untouched).", "check": "any",
              "after": "All clean."},
}

LESSONS = [  # (what they asked, title, steps)
    (r"\b(?:list|see|show|view)\b.*\b(?:files?|folders?|what'?s\s+in)\b|\bls\b", "How to list your files in Terminal",
     ["pwd", "ls", "ls -l", "ls docs"]),
    (r"\b(?:make|create|new)\b.*\b(?:folder|directory|dir)\b|\bmkdir\b", "How to make a folder in Terminal",
     ["cd desktop", "mkdir", "ls", "open here"]),
    (r"\b(?:change|switch|go\s+(?:to|into)|move\s+(?:to|into|between)|navigate)\b.*\b(?:folders?|director(?:y|ies)|"
     r"desktop|documents)\b|\bcd\b", "How to move between folders in Terminal", ["pwd", "cd desktop", "pwd",
                                                                                 "cd up", "cd home"]),
    (r"\bwhere\s+am\s+i\b|\bwhich\s+folder\b|\bpwd\b", "How to see which folder you're in", ["pwd", "ls"]),
    (r"\bopen\b.*\b(?:finder|folder)\b", "How to open a folder in Finder from Terminal", ["cd desktop", "open here"]),
    (r".", "How to use the Terminal", ["pwd", "ls", "cd desktop", "ls", "cd up", "clear"]),
]


def find(text: str) -> tuple[str, list[dict]] | None:
    """A Terminal lesson for 'show me how to use the terminal' / 'how do I list my files in terminal' /
    'how do I make a folder in terminal', or None if the request isn't about Terminal."""
    t = (text or "").strip()
    if not _TERMINAL.search(t):
        return None
    if not re.search(r"\b(?:how|show|teach|learn|help|walk|guide|lesson|tutorial|explain|use|using)\b", t, re.I):
        return None
    for pat, title, keys in LESSONS:
        if re.search(pat, _TERMINAL.sub(" ", t), re.I):
            return title, [OPEN] + [dict(STEPS[k], key=k) for k in keys]
    return None


_PROMPT_LINE = re.compile(r"^(?P<prompt>.*?[%$#>])\s(?P<cmd>.*)$")


def new_commands(before: str, after: str) -> list[tuple[str, str, bool]]:
    """What was typed and run since `before`: [(command, its output, finished)]."""
    text = after[len(before):] if after.startswith(before) else after[-3000:]
    lines = (before.rsplit("\n", 1)[-1] + text).split("\n") if after.startswith(before) else text.split("\n")
    out, cur = [], None
    for ln in lines:
        m = _PROMPT_LINE.match(ln)
        if m and re.search(r"[%$#]\s*$", m.group("prompt") + " ") and ("@" in m.group("prompt") or
                                                                     m.group("prompt").strip().endswith(("%", "$"))):
            if cur is not None:
                out.append((cur[0], "\n".join(cur[1]).strip(), True))
            cur = (m.group("cmd").strip(), [])
        elif cur is not None:
            cur[1].append(ln)
    return [c for c in out if c[0]]


def explain_error(cmd: str, output: str, want: str) -> str:
    low = output.lower()
    if "command not found" in low:
        return (f"Terminal didn't recognise `{cmd.split()[0]}` (it says *command not found*): that's usually a typo. "
                f"Try again, exactly like this: `{want}`")
    if "no such file or directory" in low:
        return (f"Terminal couldn't find that folder or file (*No such file or directory*). Check the spelling, "
                f"and try: `{want}`")
    if "permission denied" in low:
        return "Your Mac said *Permission denied*: that place is protected. Let's stay in your own folders. " \
               f"Try: `{want}`"
    if "file exists" in low:
        return "That folder already exists, which is fine! It's there."
    return f"That wasn't quite the command for this step. Try: `{want}`"


class TerminalLesson:
    """Runs one Terminal lesson through the chat. `commands` is a list the chat puts 'next'/'stop'/'repeat' into."""

    def __init__(self, title: str, steps: list[dict], link, send, cancel: asyncio.Event, commands: list[str],
                 poll: float = 1.0, step_timeout: float = 300.0):
        self.title, self.steps, self.link, self.send = title, steps, link, send
        self.cancel, self.commands, self.poll, self.step_timeout = cancel, commands, poll, step_timeout

    async def _state(self) -> dict:
        return await self.link.request("mac", "terminal", {"op": "state"}, timeout=20)

    async def _say(self, text: str) -> None:
        await self.send({"type": "token", "text": text})

    async def _point(self, st: dict, label: str) -> None:
        r = st.get("rect")
        if not r:
            return
        try:  # at the bottom of the Terminal window, where the typing happens
            await self.link.request("cursor", "move", {"x": r[0] + min(r[2] * 0.3, 220), "y": r[1] + r[3] - 40,
                                                       "label": label}, timeout=15)
        except Exception:  # noqa: BLE001 - pointing is a nice extra; the lesson goes on without it
            pass

    def _cmd(self) -> str | None:
        return self.commands.pop(0) if self.commands else None

    async def run(self) -> str:
        total = len([s for s in self.steps if not s.get("open")])
        await self._say(f"**{self.title}**\n\nI'll show you each command and what it does. **You type it** and press "
                        "Return; I'll watch the Terminal window and tell you how it went. Say **next** to skip a "
                        "step or **stop the lesson** to end.\n")
        n = 0
        for step in self.steps:
            if self.cancel.is_set():
                return "stopped"
            if step.get("open"):
                st = await self._state()
                if st.get("running") and st.get("windows"):
                    await self._say("\nTerminal is already open.\n")
                    continue
                await self._say("\n" + step["say"] + "\n")
                if not await self._wait_open():
                    return "stopped" if self.cancel.is_set() else "timeout"
                await self._say("\nTerminal is open.\n")
                continue
            n += 1
            res = await self._teach(step, n, total)
            if res in ("stopped", "timeout"):
                return res
        await self._say("\n\n**You did it!** You just used the Terminal like a pro. Ask me “how do I … in "
                        "Terminal” any time.")
        return "done"

    async def _wait_open(self) -> bool:
        end = time.time() + self.step_timeout
        while time.time() < end and not self.cancel.is_set():
            c = self._cmd()
            if c in ("next", "stop"):
                return c == "next"
            try:
                st = await self._state()
            except Exception:  # noqa: BLE001
                st = {}
            if st.get("running") and st.get("windows"):
                return True
            await asyncio.sleep(self.poll)
        return False

    async def _teach(self, step: dict, n: int, total: int) -> str:
        await self._say(f"\n**Step {n} of {total}:** {step['say']}\n*What it does:* {step['what']}\n")
        st = await self._state()
        if not (st.get("running") and st.get("windows")):
            await self._say("(Terminal's window is closed: open it again with ⌘ + Space, Terminal, Return.)\n")
            if not await self._wait_open():
                return "stopped" if self.cancel.is_set() else "timeout"
            st = await self._state()
        await self._point(st, f"Type: {step['cmd']}")
        before = st.get("text", "")
        seen = 0
        end = time.time() + self.step_timeout
        accept = re.compile(rf"^(?:{step.get('accept') or re.escape(step['cmd'])})\s*$", re.I)
        while time.time() < end:
            if self.cancel.is_set():
                return "stopped"
            c = self._cmd()
            if c == "stop":
                return "stopped"
            if c == "next":
                await self._say("Okay, skipping this one.\n")
                return "skipped"
            if c == "repeat":
                await self._say(f"Again: {step['say']}\n")
            await asyncio.sleep(self.poll)
            try:
                st = await self._state()
            except Exception as exc:  # noqa: BLE001
                await self._say(f"\nI can't see Terminal: {exc}\n")
                return "stopped"
            if st.get("busy"):
                continue  # still running
            ran = new_commands(before, st.get("text", ""))
            if len(ran) <= seen:
                continue
            for cmd, output, _ in ran[seen:]:
                m = accept.match(cmd)
                if m:
                    ok, note = await self._check(step, cmd, output, m)
                    if ok:
                        await self._say(f"✅ {note}\n")
                        return "ok"
                    await self._say(f"⚠️ {note}\n")
                elif cmd.strip():
                    await self._say(f"⚠️ You typed `{cmd}`. {explain_error(cmd, output, step['cmd'])}\n")
            seen = len(ran)
        await self._say("\nStill there? Say **next** to skip this step, or **stop the lesson** to end.\n")
        return "timeout"

    async def _check(self, step: dict, cmd: str, output: str, m) -> tuple[bool, str]:
        low = output.lower()
        if re.search(r"command not found|no such file|permission denied|not a directory|illegal option", low):
            return False, explain_error(cmd, output, step["cmd"])
        kind = step.get("check")
        if kind == "path" and not re.search(r"(?m)^/", output):
            return False, f"I didn't see a folder path. Try `{step['cmd']}` again."
        if kind == "made":
            name = (m.groupdict().get("name") or "RoxxePractice").strip("'\"")
            where = "~/Desktop/" + name if "/" not in name else name
            try:
                res = await self.link.request("mac", "terminal", {"op": "exists", "path": where}, timeout=15)
            except Exception:  # noqa: BLE001
                res = {"exists": True}
            if not res.get("exists") and "file exists" not in low:
                return True, (f"Done! (I couldn't spot `{name}` on your Desktop, so you may have been in another "
                              "folder. That's okay: it's in whichever folder you were in.)")
            return True, step["after"].replace("RoxxePractice", name)
        if kind == "output" and not output.strip():
            return True, "It ran. This folder is empty, so there was nothing to list."
        return True, step["after"]
