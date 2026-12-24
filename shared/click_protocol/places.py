"""Where things are on each kind of computer: Mac, Windows 11 and 10, and Linux's desktops (Ubuntu, GNOME, KDE, Cinnamon, Xfce, MATE),
their settings, and the web browsers. Facts only: no AI, so the answer is right and instant.

SPOTS: things you can see on Windows and Linux (macmap.py has the Mac's). SETTINGS: the way to each settings page.
web(): where things are in Safari, Chrome, Edge, Firefox and Brave.
"""
from __future__ import annotations

import re

LIKE = {"win10": "win11", "ubuntu": "gnome", "gnome": "linux", "kde": "linux", "cinnamon": "linux", "xfce": "linux", "mate": "linux"}


def for_look(table: dict, look: str):
    """The entry for this desktop, or for the one it's most like."""
    while look:
        if look in table:
            return table[look]
        look = LIKE.get(look, "")
    return None


def _win(where: str, say: str, win10: tuple[str, str] | None = None) -> dict:
    return {"win11": (where, say), **({"win10": win10} if win10 else {})}


_KDE_TRAY = "at the right end of the panel along the bottom, next to the clock"
_SYS = "Click the top-right corner of the screen"
# key: (words people use, what its real button is called, {desktop: (where to look, what to say)})
SPOTS: dict[str, tuple[list[str], str, dict]] = {
    "start": (["start", "start menu", "start button", "windows button", "windows logo", "app launcher", "launchpad", "apple menu", "main menu",
               "all apps", "all my apps", "app list", "apps", "activities", "app grid", "programs"],
              r"^start$|^activities$|application launcher|show app(?:lication)?s|kickoff|^menu$|^applications$|whisker", {
        **_win("start", "This is the Start button: all your apps, Settings and the power button are in here. (The Windows key opens it too.)"),
        "ubuntu": ("apps", "Show Apps (the Ubuntu logo or a grid of dots) is at the end of the dock on the left. The Super key, the one with the Windows logo, lets you type an app's name."),
        "gnome": ("topleft", "Activities is in the top-left corner: it shows your apps and open windows. The Super key (with the Windows logo) opens it too."),
        "kde": ("start", "This is the application launcher, in the bottom-left corner: all your apps and the power buttons are in here."),
        "cinnamon": ("start", "This is the Menu button, in the bottom-left corner: all your apps, settings and the power buttons are in here."),
        "xfce": ("start", "This is the Applications menu, in the corner of the panel: all your apps are in here."),
        "mate": ("start", "The Applications menu is in the corner of the panel: all your apps are in here."),
        "linux": ("start", "Your apps menu is in a corner of the panel. The Super key (with the Windows logo) usually opens it.")}),
    "search": (["search", "search bar", "search box", "windows search", "spotlight", "magnifying glass"], r"^search\b|type here to search", {
        **_win("search", "Search is on the taskbar, next to Start: it finds apps, files and settings. (Or press the Windows key and just type.)"),
        "linux": ("start", "Press the Super key (with the Windows logo) and just type: it finds your apps and files.")}),
    "taskbar": (["taskbar", "task bar", "dock", "panel", "bottom bar", "app bar", "dash"], "", {
        **_win("bar", "This is the taskbar: your open and pinned apps, with Start on it and the clock at the right end."),
        "ubuntu": ("bar", "This is the dock: your favorite and open apps. Trash and Show Apps are at its end."),
        "gnome": ("topleft", "Your dock shows when you open Activities (top-left corner, or the Super key)."),
        "linux": ("bar", "This is the panel: your apps menu, open windows and the clock are on it.")}),
    "top bar": (["top bar", "menu bar", "status bar"], "", {
        **_win("bar", "Windows has no bar along the top. The taskbar at the bottom has Start, your apps, Wi-Fi, sound and the clock."),
        "gnome": ("top", "This is the top bar: Activities on the left, the clock in the middle, and Wi-Fi, sound and power on the right."),
        "linux": ("bar", "The clock, Wi-Fi and sound are on the panel, next to each other.")}),
    "wi-fi": (["wi-fi", "wifi", "wi fi", "wireless", "internet", "internet connection", "network"], r"network|wi-?fi|internet access", {
        **_win("tray", "Wi-Fi is here, next to the clock: click the network, sound and battery icons, then the Wi-Fi button (its arrow shows the networks).",
               ("tray", "This is the network icon, next to the clock: click it to see the Wi-Fi networks.")),
        "gnome": ("topright", f"{_SYS} (network, sound and power icons), then Wi-Fi: its arrow shows the networks."),
        "kde": ("tray", f"The network icon is {_KDE_TRAY}: click it to see the Wi-Fi networks."),
        "linux": ("tray", "The network icon is on the panel, near the clock: click it to see the Wi-Fi networks.")}),
    "bluetooth": (["bluetooth", "headphones", "airpods"], r"bluetooth", {
        **_win("tray", "Click the network, sound and battery icons next to the clock: Bluetooth is one of the buttons that opens.",
               ("notes", "Open the action center (the speech bubble at the right end of the taskbar): Bluetooth is one of the buttons.")),
        "gnome": ("topright", f"{_SYS}: Bluetooth is one of the buttons."),
        "kde": ("tray", f"The Bluetooth icon is {_KDE_TRAY} (it may be behind the little arrow)."),
        "linux": ("tray", "The Bluetooth icon is on the panel, near the clock.")}),
    "sound": (["sound", "volume", "speaker", "audio", "volume slider"], r"volume|speaker|\bsound\b", {
        **_win("tray", "Volume is here, next to the clock: click the network, sound and battery icons and drag the slider.",
               ("tray", "This is the speaker icon, next to the clock: click it and drag the slider.")),
        "gnome": ("topright", f"{_SYS}: the volume slider is at the top of what opens."),
        "kde": ("tray", f"The speaker icon is {_KDE_TRAY}."), "linux": ("tray", "The speaker icon is on the panel, near the clock.")}),
    "brightness": (["brightness", "screen brightness", "display brightness"], r"brightness", {
        **_win("tray", "On a laptop: click the network, sound and battery icons next to the clock and drag the sun slider. (Monitors have their own buttons.)",
               ("notes", "On a laptop: open the action center (the speech bubble at the right end of the taskbar) and drag the slider at the bottom.")),
        "gnome": ("topright", f"On a laptop: {_SYS[0].lower() + _SYS[1:]} and drag the sun slider."),
        "kde": ("tray", f"On a laptop: click the battery icon {_KDE_TRAY}, then drag the brightness slider."),
        "linux": ("tray", "On a laptop: click the battery icon near the clock. The brightness keys on your keyboard work too.")}),
    "battery": (["battery", "battery percentage", "charge", "power"], r"battery|power", {
        **_win("tray", "The battery is here, next to the clock. Point at it to see how much is left."),
        "gnome": ("topright", "The battery is in the top-right corner of the screen: click it to see how much is left."),
        "kde": ("tray", f"The battery is {_KDE_TRAY}."), "linux": ("tray", "The battery icon is on the panel, near the clock.")}),
    "clock": (["clock", "time", "date", "date and time", "calendar date"], r"\bclock\b|^\W*\d{1,2}[:.]\d{2}\b", {
        **_win("clock", "The clock is at the right end of the taskbar. Click it for the calendar."),
        "gnome": ("topmiddle", "The clock is in the middle of the top bar. Click it for the calendar and your notifications."),
        "linux": ("clock", "The clock is at the end of the panel. Click it for the calendar.")}),
    "notifications": (["notifications", "notification center", "action center", "alerts"], r"notification|action center", {
        **_win("clock", "Click the clock at the right end of the taskbar: your notifications open above the calendar.",
               ("notes", "This is the action center (the speech bubble at the right end of the taskbar): your notifications are in here.")),
        "gnome": ("topmiddle", "Click the clock in the middle of the top bar: your notifications are next to the calendar."),
        "linux": ("tray", "Notifications are on the panel, near the clock (often a bell).")}),
    "quick settings": (["quick settings", "control center", "control centre", "toggles", "system menu", "airplane mode"], r"quick settings", {
        **_win("tray", "Click the network, sound and battery icons next to the clock: Wi-Fi, Bluetooth, sound and brightness are all in here.",
               ("notes", "Open the action center (the speech bubble at the right end of the taskbar): the quick buttons are at the bottom.")),
        "gnome": ("topright", f"{_SYS}: Wi-Fi, Bluetooth, sound, brightness and power are all in here."),
        "linux": ("tray", "The quick icons (network, sound, battery) are on the panel, near the clock.")}),
    "hidden icons": (["hidden icons", "system tray", "tray", "little arrow", "up arrow"], r"hidden icons|show hidden", {
        **_win("tray", "Click the little ^ arrow left of the icons by the clock: apps running in the background are in there."),
        "linux": ("tray", "The small icons for background apps are on the panel, near the clock.")}),
    "trash": (["trash", "trash can", "bin", "recycle bin", "garbage", "deleted files", "recycling bin"], r"recycle bin|^trash\b|rubbish bin|wastebasket", {
        **_win("desktop", "The Recycle Bin is on your desktop, usually in the top-left corner. (Windows key + D shows the desktop.)"),
        "ubuntu": ("barend", "The Trash is at the bottom end of the dock on the left. It's also in Files, in the list on the left."),
        "gnome": ("", "The Trash is in the Files app: open Files and click Trash in the list on the left."),
        "kde": ("desktop", "The Trash is in Dolphin (your files app), in the list on the left. Some computers also have it on the desktop."),
        "cinnamon": ("", "The Trash is in Files, in the list on the left. (It shows on the desktop too when something is in it.)"),
        "xfce": ("desktop", "The Trash is on your desktop, and in the list on the left of the file manager."),
        "linux": ("", "The Trash is in your files app, in the list on the left.")}),
    "files": (["files", "file explorer", "my files", "finder", "file manager", "documents", "documents folder", "downloads", "downloads folder",
               "my downloads", "download folder", "pictures folder", "my documents"], r"file explorer|^files\b|dolphin|nemo|thunar|caja|file manager", {
        **_win("app:File Explorer", "This is File Explorer (the yellow folder on the taskbar): Downloads, Documents and Pictures are in the list on its left. (Windows key + E opens it.)"),
        "kde": ("app:Dolphin", "Your files are in Dolphin (the folder icon): Downloads, Documents and Pictures are in its list on the left."),
        "linux": ("app:Files", "Your files are in the Files app (the folder icon): Downloads, Documents and Pictures are in its list on the left.")}),
    "settings": (["settings", "system settings", "system preferences", "preferences", "computer settings", "pc settings", "control panel"], r"^(?:system )?settings\b", {
        **_win("start", "Settings (the gear) is in the Start menu. (Windows key + I opens it, or just ask me to open Settings.)"),
        "gnome": ("topright", f"{_SYS}, then the gear: that opens Settings."),
        "kde": ("start", "System Settings is in the application launcher (bottom-left corner): open it and type \u201csettings\u201d."),
        "cinnamon": ("start", "System Settings is in the Menu (bottom-left corner), on its left side."),
        "linux": ("start", "Settings is in your apps menu. (Or just ask me to open Settings.)")}),
    "shut down": (["shut down", "shutdown", "power button", "power off", "turn off", "restart", "reboot", "log out", "sign out", "sleep"], r"^power$|^shut ?down", {
        **_win("start", "Open Start, then click the power button at the bottom: Sleep, Shut down and Restart are there. (Sign out is under your name.)"),
        "gnome": ("topright", f"{_SYS}, then the power button: Restart, Power Off and Log Out are there."),
        "kde": ("start", "Open the application launcher (bottom-left corner): Sleep, Restart and Shut Down are at the bottom."),
        "cinnamon": ("start", "Open the Menu (bottom-left corner): lock, log out and power are the last buttons on its left side."),
        "linux": ("start", "Log out, restart and shut down are in your apps menu, or in the corner of the panel under your name.")}),
    "desktop": (["show desktop", "show desktop button", "my desktop", "desktop"], r"show desktop", {
        **_win("corner", "The far right end of the taskbar shows the desktop when you click it. (Windows key + D does it too.)"),
        "linux": ("", "Press Super + D (the key with the Windows logo, and D) to see your desktop.")}),
    "task manager": (["task manager", "activity monitor", "force quit", "frozen app", "system monitor"], r"^task manager", {
        **_win("start", "Right-click Start and choose Task Manager, or press Ctrl + Shift + Esc. Click the stuck app, then End task."),
        "linux": ("start", "Open System Monitor from your apps menu, click the stuck app, then End Process.")}),
    "app store": (["app store", "microsoft store", "windows store", "software center", "software", "store"], r"microsoft store|software|app center|discover", {
        **_win("app:Microsoft Store", "The Microsoft Store is in the Start menu (often on the taskbar too)."),
        "ubuntu": ("app:App Center", "App Center (it's called Ubuntu Software on older versions) is in the dock or your apps: new apps come from there."),
        "kde": ("app:Discover", "Discover is in your apps menu: new apps and updates come from there."),
        "cinnamon": ("app:Software Manager", "Software Manager is in the Menu: new apps come from there."),
        "linux": ("app:Software", "The Software app is in your apps menu: new apps come from there.")}),
    "close button": (["close button", "red button", "x button", "the x", "x", "close window"], r"^close$", {
        **_win("win:close", "The X in the top-right corner of the window closes it. (Alt + F4 does it too.)"),
        "linux": ("win:close", "The X in the corner of the window closes it. (Alt + F4 does it too.)")}),
    "minimize button": (["minimize button", "minimise button", "yellow button", "minimize", "minimise"], r"^minimi[sz]e$", {
        **_win("win:min", "The line (\u2013) in the top-right corner of the window puts it down on the taskbar."),
        "gnome": ("win:min", "On some Linux desktops there's no minimize button: press Super + H (the key with the Windows logo, and H)."),
        "ubuntu": ("win:min", "The line (\u2013) in the top-right corner of the window hides it. Click its icon in the dock to bring it back."),
        "linux": ("win:min", "The minimize button is in the corner of the window, next to the X.")}),
    "maximize button": (["maximize button", "maximise button", "green button", "maximize", "maximise", "full screen button", "full screen"], r"^(?:maximi[sz]e|restore)", {
        **_win("win:full", "The square in the top-right corner makes the window fill the screen. (F11 is full screen in a browser.)"),
        "linux": ("win:full", "Double-click the bar at the top of the window to make it fill the screen. (F11 is full screen in a browser.)")}),
}

_LITTLE = re.compile(r"^(?:the|my|your|a|an)\s+|\s+(?:icon|app|thing|on (?:my|the|this) (?:pc|computer|screen|laptop|taskbar|desktop|windows)|on windows(?: 1[01])?|"
                     r"on linux|on ubuntu|located|at)$")


def clean(q: str) -> str:
    q = (q or "").lower().replace("\u2011", "-").strip(" ?.!\"'")
    for _ in range(3):
        q = _LITTLE.sub("", q).strip()
    return q


def spot(query: str, look: str) -> dict | None:
    """{"key", "where", "say", "button"} for something every Windows or Linux screen has, or None. Whole names only."""
    q = clean(query)
    for key, (words, button, looks) in SPOTS.items():
        if q == key or q in words:
            hit = for_look(looks, look)
            return {"key": key, "where": hit[0], "say": hit[1], "button": button} if hit else None
    return None


# ---- settings: the way to each page -----------------------------------------------------------------------------------
_W11 = {"Wi-Fi": "Network & internet > Wi-Fi", "Bluetooth": "Bluetooth & devices", "Network": "Network & internet", "Displays": "System > Display",
        "Sound": "System > Sound", "Battery": "System > Power & battery", "Wallpaper": "Personalization > Background", "Privacy & Security": "Privacy & security",
        "Accessibility": "Accessibility", "Notifications": "System > Notifications", "Software Update": "Windows Update", "Keyboard": "Time & language > Typing",
        "Trackpad": "Bluetooth & devices > Touchpad", "Mouse": "Bluetooth & devices > Mouse", "Appearance": "Personalization > Colors",
        "Desktop & Dock": "Personalization > Taskbar", "Users & Groups": "Accounts > Other users", "Lock Screen": "Personalization > Lock screen",
        "Touch ID & Password": "Accounts > Sign-in options", "Storage": "System > Storage", "Date & Time": "Time & language > Date & time", "Focus": "System > Focus",
        "Screen Time": "Accounts > Family", "Printers & Scanners": "Bluetooth & devices > Printers & scanners", "General": "System > About",
        "Apple Account": "Accounts > Your info", "Default Apps": "Apps > Default apps", "Installed Apps": "Apps > Installed apps", "Startup Apps": "Apps > Startup"}
_W10 = {"Wi-Fi": "Network & Internet > Wi-Fi", "Bluetooth": "Devices > Bluetooth & other devices", "Network": "Network & Internet", "Battery": "System > Power & sleep",
        "Privacy & Security": "Privacy", "Accessibility": "Ease of Access", "Notifications": "System > Notifications & actions",
        "Software Update": "Update & Security > Windows Update", "Keyboard": "Devices > Typing", "Trackpad": "Devices > Touchpad", "Mouse": "Devices > Mouse",
        "Users & Groups": "Accounts > Family & other users", "Date & Time": "Time & Language > Date & time", "Focus": "System > Focus assist",
        "Screen Time": "Accounts > Family & other users", "Printers & Scanners": "Devices > Printers & scanners", "Installed Apps": "Apps > Apps & features"}
_GNOME = {"Wi-Fi": "Wi-Fi", "Bluetooth": "Bluetooth", "Network": "Network", "Displays": "Displays", "Sound": "Sound", "Battery": "Power", "Wallpaper": "Appearance",
          "Privacy & Security": "Privacy & Security", "Accessibility": "Accessibility", "Notifications": "Notifications", "Keyboard": "Keyboard",
          "Trackpad": "Mouse & Touchpad", "Mouse": "Mouse & Touchpad", "Appearance": "Appearance", "Users & Groups": "System > Users",
          "Lock Screen": "Privacy & Security > Screen Lock", "Touch ID & Password": "System > Users", "Date & Time": "System > Date & Time", "Focus": "Notifications",
          "Printers & Scanners": "Printers", "General": "System > About", "Apple Account": "Online Accounts", "Default Apps": "Apps > Default Apps",
          "Installed Apps": "Apps"}
_KDE = {"Wi-Fi": "Wi-Fi & Networking", "Bluetooth": "Bluetooth", "Network": "Wi-Fi & Networking", "Displays": "Display & Monitor", "Sound": "Sound",
        "Battery": "Power Management", "Accessibility": "Accessibility", "Notifications": "Notifications", "Keyboard": "Keyboard", "Trackpad": "Mouse & Touchpad",
        "Mouse": "Mouse & Touchpad", "Appearance": "Colors & Themes", "Users & Groups": "Users", "Lock Screen": "Screen Locking", "Touch ID & Password": "Users",
        "Date & Time": "Date & Time", "Printers & Scanners": "Printers", "General": "About this System", "Default Apps": "Default Applications"}
_CINN = {"Wi-Fi": "Network", "Bluetooth": "Bluetooth", "Network": "Network", "Displays": "Display", "Sound": "Sound", "Battery": "Power Management",
         "Wallpaper": "Backgrounds", "Accessibility": "Accessibility", "Notifications": "Notifications", "Keyboard": "Keyboard", "Trackpad": "Mouse and Touchpad",
         "Mouse": "Mouse and Touchpad", "Appearance": "Themes", "Desktop & Dock": "Panel", "Users & Groups": "Users and Groups", "Lock Screen": "Screensaver",
         "Touch ID & Password": "Account details", "Date & Time": "Date & Time", "Printers & Scanners": "Printers", "General": "System Info",
         "Default Apps": "Preferred Applications", "Startup Apps": "Startup Applications"}
_MAC = {**{k: k for k in ("Wi-Fi", "Bluetooth", "Network", "Displays", "Sound", "Battery", "Wallpaper", "Privacy & Security", "Accessibility", "Notifications",
                           "Keyboard", "Trackpad", "Mouse", "Appearance", "Desktop & Dock", "Users & Groups", "Lock Screen", "Touch ID & Password", "Focus",
                           "Screen Time", "Printers & Scanners", "General", "Control Center")},
        "Software Update": "General > Software Update", "Storage": "General > Storage", "Date & Time": "General > Date & Time",
        "Default Apps": "Desktop & Dock > Default web browser", "Startup Apps": "General > Login Items & Extensions", "Screen Recording": "Privacy & Security > Screen & System Audio Recording"}
SETTINGS = {"mac": _MAC, "win11": _W11, "win10": {**_W11, **_W10}, "gnome": _GNOME, "ubuntu": {**_GNOME, "Desktop & Dock": "Ubuntu Desktop"}, "kde": _KDE, "cinnamon": _CINN}
# not in the settings app at all
ELSEWHERE = {("kde", "Wallpaper"): "Right-click your desktop, then choose Desktop and Wallpaper.",
             ("gnome", "Storage"): "Open Disk Usage Analyzer from your apps: it shows what fills your disk.",
             ("ubuntu", "Software Update"): "Open Software Updater from your apps: it finds and installs updates.",
             ("gnome", "Software Update"): "Open Software from your apps and click Updates.",
             ("kde", "Software Update"): "Open Discover from your apps and click Updates.",
             ("cinnamon", "Software Update"): "Open Update Manager from the Menu.",
             ("mac", "Installed Apps"): "Open Finder and click Applications on the left. Drag an app you don't want to the Trash.",
             ("ubuntu", "Installed Apps"): "Open App Center from the dock, then Manage: your apps are listed there."}


def settings_way(pane: str, look: str) -> str | None:
    """'Open Settings > System > Display.' for this computer, or None when Roxxe isn't sure."""
    at = look
    while at:
        if (at, pane) in ELSEWHERE:
            return ELSEWHERE[(at, pane)]
        if pane in SETTINGS.get(at, {}):
            app = "System Settings" if at in ("mac", "kde", "cinnamon") else "Settings"
            return f"Open **{app} > {SETTINGS[at][pane]}**."
        at = LIKE.get(at, "") if at != "win10" else ""
    return None


# ---- web browsers -----------------------------------------------------------------------------------------------------
MENUS = {"chrome": "the three dots in the top-right corner", "edge": "the three dots in the top-right corner", "firefox": "the three lines in the top-right corner",
         "brave": "the three lines in the top-right corner"}
WEB_WORDS = {
    "history": r"(?:(?:browser|browsing|web|search|internet|safari|chrome|edge|firefox|brave)\s+)?history|(?:web)?(?:sites|pages)\s+i\s+(?:visited|went\s+to|was\s+on)",
    "clear": r"(?:(?:my|the|all)\s+)?(?:(?:browser|browsing|web|search|internet|safari|chrome|edge|firefox|brave)\s+)?(?:history|cookies|cache|browsing\s+data)",
    "downloads": r"downloads\s+(?:in|on|from)\s+(?:safari|chrome|edge|firefox|brave|my\s+browser|the\s+browser)|(?:browser|safari|chrome|edge|firefox|brave)\s+downloads|downloads\s+list",
    "bookmarks": r"bookmarks?(?:\s+bar)?|favou?rites(?:\s+bar)?|saved\s+(?:web)?(?:sites|pages)", "passwords": r"(?:saved\s+|stored\s+|(?:browser|safari|chrome|edge|firefox|brave)\s+)passwords?",
    "extensions": r"(?:browser\s+)?(?:extensions?|add-?ons?|plug-?ins\s+(?:in|on|for)\s+(?:safari|chrome|edge|firefox))",
    "private": r"(?:a\s+)?(?:private|incognito|inprivate)\s*(?:window|tab|mode|browsing)?",
    "websettings": r"(?:browser|safari|chrome|edge|firefox|brave)(?:'?s)?\s+(?:settings|preferences|menu|options)",
    "address": r"(?:the\s+)?(?:address|url|web\s+address)\s+bar|where\s+to\s+type\s+(?:a|the)\s+(?:web)?(?:site|address)", "newtab": r"(?:the\s+)?new\s+tab(?:\s+button)?|plus\s+button",
}


def web(what: str, browser: str, system: str) -> str | None:
    """Where history, downloads, passwords... are in this browser on this system."""
    mac, m = system == "mac", MENUS.get(browser)
    if browser not in ("safari", *MENUS):
        return None
    key = (lambda pc, apple: apple if mac else pc)
    ch = browser in ("chrome", "brave")
    if browser == "safari":
        return {"history": "In Safari: click **History** in the menu bar, then **Show All History** (\u2318 Y).",
                "clear": "In Safari: click **History** in the menu bar, then **Clear History** at the bottom. It clears cookies too.",
                "downloads": "In Safari: click the **down arrow** near the top-right corner, or **View > Show Downloads** (\u2325 \u2318 L).",
                "bookmarks": "In Safari: click **Bookmarks** in the menu bar. \u2318 D saves the page you're on.",
                "passwords": "Your saved passwords are in the **Passwords** app (on older Macs: **Safari > Settings > Passwords**).",
                "extensions": "In Safari: click **Safari** in the menu bar, then **Settings > Extensions**.",
                "private": "In Safari: click **File** in the menu bar, then **New Private Window** (\u21e7 \u2318 N).",
                "websettings": "In Safari: click **Safari** in the menu bar, then **Settings** (\u2318 ,).",
                "address": "In Safari: the address bar is the long box at the top of the window (\u2318 L jumps to it).",
                "newtab": "In Safari: click the **+** near the top-right corner of the window (\u2318 T)."}.get(what)
    name = {"chrome": "Chrome", "edge": "Edge", "firefox": "Firefox", "brave": "Brave"}[browser]
    fav = "Favorites" if browser == "edge" else "Bookmarks"
    priv, pk = {"chrome": ("New Incognito window", "N"), "edge": ("New InPrivate window", "N"), "firefox": ("New private window", "P"), "brave": ("New private window", "N")}[browser]
    dl = {"edge": key("Ctrl + J", "\u2325 \u2318 L"), "firefox": "\u2318 J" if mac else "Ctrl + Shift + Y" if system == "linux" else "Ctrl + J"}.get(browser, key("Ctrl + J", "\u21e7 \u2318 J"))
    pw = {"chrome": "**Passwords and autofill > Google Password Manager**", "edge": "**Settings**, then the passwords section", "firefox": "**Passwords**", "brave": "**Settings**, then search for \u201cpasswords\u201d"}[browser]
    return f"In {name}: " + {
        "history": f"click {m}, then **History** ({key('Ctrl + H', chr(0x21e7) + ' ' + chr(0x2318) + ' H' if browser == 'firefox' else chr(0x2318) + ' Y')}).",
        "clear": f"press **{key('Ctrl + Shift + Delete', chr(0x21e7) + ' ' + chr(0x2318) + ' Delete')}**, choose how far back and what to clear, then confirm. (Tick only what you want gone: clearing cookies signs you out of websites.)",
        "downloads": f"click {m}, then **Downloads** ({dl}).",
        "bookmarks": f"click {m}, then **{fav if browser != 'chrome' else 'Bookmarks and lists'}**. {key('Ctrl + D', chr(0x2318) + ' D')} saves the page you're on.",
        "passwords": f"click {m}, then {pw}.",
        "extensions": (f"click the **puzzle piece** to the right of the address bar{', then **Manage extensions**' if browser != 'firefox' else ''}."),
        "private": f"click {m}, then **{priv}** ({key('Ctrl + Shift + ' + pk, chr(0x21e7) + ' ' + chr(0x2318) + ' ' + pk)}).",
        "websettings": f"click {m}, then **Settings**.",
        "address": f"the address bar is the long box at the top of the window ({key('Ctrl + L', chr(0x2318) + ' L')} jumps to it).",
        "newtab": f"click the **+** right after your last tab, along the top ({key('Ctrl + T', chr(0x2318) + ' T')})."}[what]


# what those things are called when an app describes its own buttons
WEB_BUTTONS = {"address": r"address and search|smart search|search with .* or enter address|search or enter|address bar", "newtab": r"^(?:open a )?new tab$",
               "extensions": r"^extensions$", "websettings": r"^(?:chrome|settings and more.*|open application menu|customi[sz]e and control.*|main menu|brave)$",
               "bookmarks": r"bookmark this (?:tab|page)|add this page to favou?rites|star this page", "downloads": r"^downloads?$|show downloads"}


def web_word(query: str) -> str | None:
    """The browser thing a few words name ("the address bar" -> "address"), or None."""
    q = clean(re.sub(r"\s+(?:in|on)\s+(?:safari|(?:google\s+)?chrome|(?:microsoft\s+)?edge|firefox|brave|my\s+browser|the\s+browser)$", "", (query or "").strip(" ?.!"), flags=re.I))
    for what, pat in WEB_WORDS.items():
        if what != "clear" and re.fullmatch(pat, q, re.I):
            return what
    return None
