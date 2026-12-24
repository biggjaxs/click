"""The ready-made lessons in Windows' and Linux's own words (guides.py has the Mac ones; the titles match).

Linux looks different on every computer (GNOME, KDE, Cinnamon), so those steps say what works on all of them."""
from __future__ import annotations


def _t(say: str, wait: float = 8) -> dict:
    return {"say": say, "wait_text": wait}


WINDOWS: dict[str, list[dict]] = {
    "How to send an email": [
        _t("Open your email: the Outlook app, or Gmail or Outlook in your web browser."),
        {"target": "New mail", "say": "Click New mail (in Gmail it's called Compose)."},
        _t("Type the email address of who it's for next to To, then a short subject.", 10),
        _t("Write your message in the big space underneath.", 10),
        {"target": "Send", "say": "When you're happy with it, click Send."}],
    "How to send a text": [
        {"app": "Phone Link", "say": "Open Phone Link. The first time, it shows you how to connect your phone."},
        {"target": "Messages", "say": "Click Messages at the top."},
        {"target": "New message", "say": "Click New message, then type the person's name or number."},
        _t("Type your message at the bottom, then press Enter to send it.")],
    "How to make a note": [
        {"app": "Notepad", "say": "Open Notepad."},
        _t("Type your note.", 9),
        _t("Press Ctrl + S to save it, give it a name, then click Save.", 9)],
    "How to lock your screen": [
        _t("Press the Windows key + L together. Your screen locks right away."),
        _t("You can also just tell me: \u201clock my screen\u201d.", 4)],
    "How to take a screenshot": [
        _t("Press Windows key + Shift + S together, then drag a box around the part you want."),
        _t("Or press Windows key + Print Screen to capture the whole screen."),
        _t("Whole-screen pictures are saved in Pictures, in the Screenshots folder.", 6)],
    "How to connect to Wi-Fi": [
        _t("Click the network icon in the bottom-right corner, next to the clock (or press Windows key + A)."),
        _t("Turn Wi-Fi on if it's off, then click the little arrow or the Wi-Fi name to see the networks."),
        _t("Pick your network, click Connect, then type its password if it asks.", 10)],
    "How to change your wallpaper": [
        {"app": "Settings", "say": "Open Settings."},
        {"target": "Personalization", "say": "Click Personalization."},
        {"target": "Background", "say": "Click Background."},
        _t("Click any picture you like, or Browse photos to use your own. It changes right away.", 10)],
    "How to turn on Dark Mode": [
        {"app": "Settings", "say": "Open Settings."},
        {"target": "Personalization", "say": "Click Personalization."},
        {"target": "Colors", "say": "Click Colors."},
        _t("Next to \u201cChoose your mode\u201d (\u201cChoose your color\u201d on Windows 10), pick Dark or Light.")],
    "How to empty the Trash": [
        _t("Find the Recycle Bin on your desktop and right-click it."),
        _t("Choose Empty Recycle Bin. Windows asks to make sure, because this can't be undone.", 9)],
    "How to bookmark a page": [
        _t("Go to the page you want to keep in your web browser."),
        _t("Press Ctrl + D, then click Done or Save.")],
    "How to close an app": [
        _t("Click on the app you want to close so it's in front.", 6),
        _t("Click the X in its top-right corner, or press Alt + F4."),
        _t("If it's frozen, press Ctrl + Shift + Esc, click the app in the list, then End task.", 9)],
    "How to make a folder": [
        {"app": "File Explorer", "say": "Open File Explorer and go to where you want the folder."},
        _t("Press Ctrl + Shift + N, type its name, then press Enter.", 9)],
    "How to add a calendar event": [
        _t("Open your calendar: the Outlook app, or Google Calendar in your web browser."),
        _t("Double-click the day and time of your event (in Google Calendar, one click).", 9),
        _t("Type a name for it, then click Save.", 7)],
}

LINUX: dict[str, list[dict]] = {
    "How to send an email": [
        _t("Open your email: an app like Thunderbird, or Gmail or Outlook in your web browser."),
        _t("Click Write, New message or Compose."),
        _t("Type the email address of who it's for next to To, then a short subject.", 10),
        _t("Write your message in the big space underneath, then click Send.", 10)],
    "How to send a text": [
        _t("Open your web browser and go to messages.google.com/web (for Android phones)."),
        _t("Scan the square code on the page with the Messages app on your phone.", 10),
        _t("Click Start chat, pick the person, type your message, then press Enter.", 10)],
    "How to make a note": [
        {"app": "Text Editor", "say": "Open Text Editor."},
        _t("Type your note.", 9),
        _t("Press Ctrl + S to save it, give it a name, then click Save.", 9)],
    "How to lock your screen": [
        _t("Press the Super key (the one with the Windows logo) + L together. Your screen locks right away."),
        _t("You can also just tell me: \u201clock my screen\u201d.", 4)],
    "How to take a screenshot": [
        _t("Press the Print Screen key (often written PrtSc)."),
        _t("Choose the whole screen or drag a box, then save it. Most computers put it in Pictures.", 9)],
    "How to connect to Wi-Fi": [
        _t("Click the network icon near the clock (at the top or the bottom of your screen)."),
        _t("Turn Wi-Fi on if it's off, and open the list of networks."),
        _t("Pick your network, then type its password if it asks.", 10)],
    "How to change your wallpaper": [
        _t("Right-click an empty part of your desktop."),
        _t("Choose the line about the background or wallpaper (its name differs a little between Linux versions)."),
        _t("Click any picture you like. If there's an Apply button, click that too.", 10)],
    "How to turn on Dark Mode": [
        {"app": "Settings", "say": "Open Settings."},
        _t("Click Appearance (on some computers it's called Colors or Themes)."),
        _t("Pick Dark. If there's an Apply button, click that too.")],
    "How to empty the Trash": [
        _t("Open Files and click Trash in the list on the left."),
        _t("Click Empty Trash. It asks to make sure, because this can't be undone.", 9)],
    "How to bookmark a page": WINDOWS["How to bookmark a page"],
    "How to close an app": [
        _t("Click on the app you want to close so it's in front.", 6),
        _t("Click the X in the corner of its window, or press Alt + F4.")],
    "How to make a folder": [
        {"app": "Files", "say": "Open Files and go to where you want the folder."},
        _t("Right-click an empty space, choose the line for a new folder, then type its name.", 9)],
    "How to add a calendar event": [
        _t("Open your calendar: the Calendar app, or Google Calendar in your web browser."),
        _t("Click the day and time of your event.", 9),
        _t("Type a name for it, then save it.", 7)],
}


def swap(built_in: list, linux: bool) -> list:
    new = LINUX if linux else WINDOWS
    return [(pat, "How to empty the Recycle Bin" if t == "How to empty the Trash" and not linux else t, new[t]) for pat, t, _ in built_in]


def prompt(text: str, linux: bool) -> str:
    """The AI's instructions for writing a lesson, about this kind of computer."""
    pc = "Linux computer" if linux else "Windows PC"
    for a, b in (("their Mac", f"their {pc}"), ("exact Mac name", "exact name"), ("a Mac app", f"an app on a {pc}"), ("step by step mac", "step by step " + ("linux" if linux else "windows"))):
        text = text.replace(a, b)
    for a, b in (("full path from the menu bar", "full path from the window's own menus"), ("Example - Finder, make a new folder", "Example - making a new folder in an app"),
                 ("press Return", "press Enter")):
        text = text.replace(a, b)
    return text
