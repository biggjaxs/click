"""Mac keyboard shortcuts, exactly. Small AI models mostly learned Windows ("Ctrl+C"), so questions like "what's the
shortcut to copy on a Mac?" are answered from this table instead of the model's memory.
"""
from __future__ import annotations

import re

from click_protocol import computer, winfix

# (words that name the action, the shortcut, a short note)
SHORTCUTS: list[tuple[str, str, str]] = [
    (r"copy", "⌘ Command + C", "copies what's selected"),
    (r"paste(?!\s+and\s+match)", "⌘ Command + V", "pastes"),
    (r"paste\s+and\s+match|paste\s+without\s+formatting|paste\s+plain", "⌥ Option + ⇧ Shift + ⌘ Command + V",
     "pastes without the formatting"),
    (r"\bcut\b", "⌘ Command + X", "cuts what's selected"),
    (r"undo", "⌘ Command + Z", "undoes the last change"),
    (r"redo", "⇧ Shift + ⌘ Command + Z", "redoes what you undid"),
    (r"select\s+all|highlight\s+(?:all|everything)", "⌘ Command + A", "selects everything"),
    (r"\bsave\s+as\b", "⇧ Shift + ⌘ Command + S", "saves a copy with a new name"),
    (r"\bsave\b", "⌘ Command + S", "saves"),
    (r"\bprint\b", "⌘ Command + P", "prints"),
    (r"\bfind\b|search\s+(?:for\s+)?(?:a\s+)?(?:word|text)\s+(?:on|in)|find\s+(?:a\s+)?word", "⌘ Command + F",
     "finds a word on the page"),
    (r"\bbold\b", "⌘ Command + B", "makes text bold"),
    (r"\bitalic", "⌘ Command + I", "makes text italic"),
    (r"underline", "⌘ Command + U", "underlines text"),
    (r"new\s+tab", "⌘ Command + T", "opens a new tab"),
    (r"reopen\s+(?:a\s+|the\s+)?(?:closed\s+)?tab|closed\s+tab", "⇧ Shift + ⌘ Command + T", "reopens the tab you closed"),
    (r"close\s+(?:a\s+|the\s+)?tab", "⌘ Command + W", "closes the tab"),
    (r"close\s+(?:a\s+|the\s+)?window", "⌘ Command + W", "closes the window"),
    (r"new\s+window", "⌘ Command + N", "opens a new window"),
    (r"new\s+folder", "⇧ Shift + ⌘ Command + N", "makes a new folder in Finder"),
    (r"force\s+quit", "⌥ Option + ⌘ Command + Esc", "opens Force Quit (pick the app, then Force Quit)"),
    (r"\bquit\b|close\s+(?:an?\s+|the\s+)?app", "⌘ Command + Q", "quits the app"),
    (r"switch\s+(?:between\s+)?(?:open\s+)?apps|switch\s+apps|app\s+switcher|change\s+apps", "⌘ Command + Tab",
     "switches apps (keep holding ⌘ and tap Tab to pick)"),
    (r"switch\s+(?:between\s+)?windows", "⌘ Command + ` (the key above Tab)", "switches windows of the same app"),
    (r"spotlight|search\s+(?:my|the|your)\s+(?:mac|computer)", "⌘ Command + Space", "opens Spotlight search"),
    (r"screenshot\s+of\s+(?:a\s+|part|an?\s+area|a\s+section)|part\s+of\s+the\s+screen|screenshot\s+(?:of\s+)?(?:a\s+)?part",
     "⇧ Shift + ⌘ Command + 4", "lets you drag a box to capture"),
    (r"screenshot\s+(?:of\s+)?(?:a|one|the)\s+window", "⇧ Shift + ⌘ Command + 4, then Space",
     "then click the window"),
    (r"screen\s*shot|screen\s+capture|capture\s+(?:the|my)\s+screen|print\s+screen", "⇧ Shift + ⌘ Command + 3",
     "captures the whole screen (⇧⌘4 for part of it, ⇧⌘5 for more options)"),
    (r"screen\s+record", "⇧ Shift + ⌘ Command + 5", "opens screen recording"),
    (r"lock\s+(?:the\s+|my\s+)?(?:screen|mac|computer)", "⌃ Control + ⌘ Command + Q", "locks your Mac"),
    (r"emoji", "⌃ Control + ⌘ Command + Space", "opens the emoji picker (or press the \U0001f310 fn key)"),
    (r"minimi[sz]e", "⌘ Command + M", "minimizes the window"),
    (r"\bhide\b", "⌘ Command + H", "hides the app"),
    (r"refresh|reload", "⌘ Command + R", "reloads the page"),
    (r"zoom\s+in|make\s+(?:things|text|it)\s+bigger", "⌘ Command + +", "zooms in"),
    (r"zoom\s+out|make\s+(?:things|text|it)\s+smaller", "⌘ Command + -", "zooms out"),
    (r"system\s+(?:settings|preferences)", "", "click the Apple menu \uf8ff (top left), then System Settings"),
    (r"settings|preferences", "⌘ Command + ,", "opens the app's settings"),
    (r"address\s+bar|url\s+bar|location\s+bar", "⌘ Command + L", "jumps to the address bar"),
    (r"delete\s+(?:a\s+)?(?:file|item)|move\s+(?:a\s+file\s+)?to\s+(?:the\s+)?trash", "⌘ Command + Delete",
     "moves the selected file to the Trash"),
    (r"rename", "Return (in Finder)", "select the file and press Return to rename it"),
    (r"show\s+(?:the\s+)?desktop", "Fn + F11 (or spread your thumb and three fingers)", "shows the desktop"),
    (r"mission\s+control|see\s+all\s+(?:open\s+)?windows", "⌃ Control + ↑ Up Arrow", "shows all open windows"),
    (r"full\s*screen", "⌃ Control + ⌘ Command + F", "turns full screen on or off"),
    (r"(?:go\s+)?back(?:\s+a\s+page)?\b", "⌘ Command + [", "goes back a page"),
]

_ASKS = re.compile(r"\b(?:shortcut|keyboard|keys?\b|key\s+combo|hotkey|press|how\s+(?:do|can|would|should)\s+(?:i|you|we)|"
                   r"how\s+to|what\s+(?:do|should)\s+i\s+press|way\s+to)\b", re.I)
_MAC = re.compile(r"\b(?:mac|macbook|imac|macos|os\s*x|apple\s+computer)\b", re.I)


def shortcut_answer(text: str, on_mac: bool = True) -> str | None:
    """'what's the keyboard shortcut to copy on a Mac?' -> '⌘ Command + C'. None when it isn't such a question."""
    t = (text or "").strip()
    if not _ASKS.search(t):
        return None
    if not (re.search(r"\b(?:shortcut|keyboard|hotkey|key\s+combo|keys?)\b", t, re.I) or _MAC.search(t)):
        return None  # "how do I bake bread": not about the computer
    if not (winfix.WINDOWS or winfix.LINUX) and re.search(r"\b(?:windows|pc|chromebook|linux|iphone|ipad|android)\b", t, re.I) and not _MAC.search(t):
        return None
    body = re.sub(r"\b(?:on\s+(?:a|my|the)\s+)?(?:mac(?:book)?|imac|macos)\b|\bjust\s+tell\s+me\b.*$|\bdon'?t\s+do\s+it\b", " ", t,
                  flags=re.I)
    if (winfix.WINDOWS or winfix.LINUX) and not _MAC.search(t):
        return linux_answer(body) if winfix.LINUX else windows_answer(body)
    for pat, keys, note in SHORTCUTS:
        if re.search(pat, body, re.I) or re.search(pat, t, re.I):
            return f"On a Mac, press **{keys}**: it {note}." if keys else f"On a Mac, {note}."
    return None


WIN_SHORTCUTS = [
    (r"screen\s*shot|snip|(?:capture|picture\s+of)\s+(?:my\s+|the\s+)?screen", "Windows + Shift + S", "lets you pick part of the screen (Windows + Print Screen saves the whole screen)"),
    (r"screen\s+record", "Windows + Alt + R", "starts and stops recording the window you're in"),
    (r"paste\s+(?:without|plain)|plain\s+text", "Ctrl + Shift + V", "pastes without the formatting in most apps"),
    (r"clipboard\s+history", "Windows + V", "shows what you copied lately"),
    (r"\bcopy\b", "Ctrl + C", "copies what's selected"), (r"\bpaste\b", "Ctrl + V", "pastes"), (r"\bcut\b", "Ctrl + X", "cuts what's selected"),
    (r"\bredo\b", "Ctrl + Y", "does it again"), (r"\bundo\b", "Ctrl + Z", "takes back the last thing"),
    (r"select\s+(?:all|everything)", "Ctrl + A", "selects everything"), (r"\bsave\b", "Ctrl + S", "saves"), (r"\bprint\b", "Ctrl + P", "prints"),
    (r"\bfind\b|search\s+(?:a|the|this)\s+(?:page|document)", "Ctrl + F", "finds a word on the page"),
    (r"force\s+quit|not\s+responding|frozen|task\s+manager", "Ctrl + Shift + Esc", "opens Task Manager: pick the app, then End task"),
    (r"reopen|closed\s+tab", "Ctrl + Shift + T", "brings back the tab you just closed"), (r"new\s+tab", "Ctrl + T", "opens a new tab"),
    (r"close\s+(?:a\s+|the\s+|this\s+)?tab", "Ctrl + W", "closes the tab"), (r"(?:quit|close)\s+(?:an?\s+|the\s+|this\s+)?(?:app|program|window)", "Alt + F4", "closes the app you're in"),
    (r"switch\s+(?:between\s+)?(?:apps?|windows?|programs?)", "Alt + Tab", "switches between open windows"),
    (r"lock", "Windows + L", "locks the PC"), (r"(?:show|see)\s+(?:the\s+|my\s+)?desktop", "Windows + D", "shows the desktop"),
    (r"emoji", "Windows + . (period)", "opens the emoji picker"), (r"split\s*screen|side\s+by\s+side|snap", "Windows + Left or Right Arrow", "snaps the window to that half"),
    (r"zoom\s+in|bigger", "Ctrl + Plus", "makes things bigger"), (r"zoom\s+out|smaller", "Ctrl + Minus", "makes things smaller"),
    (r"full\s*screen", "F11", "turns full screen on or off"), (r"rename", "F2", "renames the selected file"), (r"refresh|reload", "F5", "reloads the page"),
    (r"\bsettings\b", "Windows + I", "opens Settings"), (r"file\s+explorer|\bfiles\b", "Windows + E", "opens File Explorer"),
    (r"delete\s+(?:a\s+)?(?:file|item)", "Delete", "moves the selected file to the Recycle Bin"), (r"\bback\b", "Alt + Left Arrow", "goes back a page"),
]


def windows_answer(text: str) -> str | None:
    for pat, keys, note in WIN_SHORTCUTS:
        if re.search(pat, text, re.I):
            return f"Press **{keys}**: it {note}."
    return None


# ("only when": told just "give Mac keys", the 3B said Canberra is "found by pressing Control+Cmd+F")
SYSTEM_NOTE = ("Only when they ask how to do something on a computer: it's a Mac, so give Mac keys and steps (⌘ Command, "
               "⌥ Option, ⌃ Control, Finder, System Settings), never Windows ones like Ctrl+C, unless they ask about Windows.")


LINUX_SHORTCUTS = [
    (r"screen\s*shot|snip|(?:capture|picture\s+of)\s+(?:my\s+|the\s+)?screen", "Print Screen", "lets you pick part of the screen, a window or all of it"),
    (r"screen\s+record", "Ctrl + Alt + Shift + R", "starts and stops a screen recording"),
    (r"lock", "Super + L (the Windows key and L)", "locks the computer"), (r"(?:show|see)\s+(?:the\s+|my\s+)?desktop", "Super + D", "shows the desktop"),
    (r"emoji", "Ctrl + . (period)", "opens the emoji picker in many apps"), (r"split\s*screen|side\s+by\s+side|snap", "Super + Left or Right Arrow", "snaps the window to that half"),
]


def linux_answer(text: str) -> str | None:
    """Most keys are the same as on Windows; the ones with the Windows key differ, and some don't exist."""
    for pat, keys, note in LINUX_SHORTCUTS + [r for r in WIN_SHORTCUTS if "Windows" not in r[1] and "Task Manager" not in r[2]]:
        if re.search(pat, text, re.I):
            return f"Press **{keys}**: it {note.replace('Recycle Bin', 'Trash')}."
    return None


if winfix.LINUX:
    SYSTEM_NOTE = ("Only when they ask how to do something on a computer: it's " + computer.about() + ", so give Linux keys and steps (Ctrl, Alt, Super key, "
                   "Files, Settings), never Mac or Windows ones, unless they ask about those.")
if winfix.WINDOWS:
    SYSTEM_NOTE = ("Only when they ask how to do something on a computer: it's " + computer.about() + ", so give Windows keys and steps (Ctrl, Alt, "
                   "Windows key, File Explorer, Settings), never Mac ones like Command, unless they ask about a Mac.")
