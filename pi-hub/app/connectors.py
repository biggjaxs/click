"""Connected plugins: Gmail, Google Calendar, Slack, Notion, Discord (online services you sign in to) and Spotify,
Reminders and Notes (apps on this Mac).

Keys and sign-ins are kept in the Mac's Keychain, never in Roxxe's files or the chat. Google sign-in happens in your
own browser (Roxxe never sees your password). Roxxe only talks to a service after you connect it, and anything that
sends (an email, a Slack or Discord message) asks you first in the chat.
"""
from __future__ import annotations

import asyncio
import base64
import datetime as dt
import hashlib
import json
import logging
import re
import secrets
import subprocess
import sys
import time

from click_protocol import pcreminders

from email.mime.text import MIMEText
from urllib.parse import urlencode

import httpx

from . import winvault

log = logging.getLogger("click.connectors")

GOOGLE_SCOPES = ["https://www.googleapis.com/auth/gmail.readonly", "https://www.googleapis.com/auth/gmail.compose",
                 "https://www.googleapis.com/auth/calendar.events"]

CONNECTORS = {
    "gmail": {"name": "Gmail", "icon": "✉️", "kind": "google",
              "what": "Check new email, search your inbox, write Gmail drafts and send them (after you say yes). "
                      "No browser needed.",
              "try": ["check my email", "search my email for receipts", "email sam@example.com about lunch tomorrow"]},
    "gcal": {"name": "Google Calendar", "icon": "📅", "kind": "google",
             "what": "What's on today or tomorrow, and add events.",
             "try": ["what's on my calendar today", "add dentist to my calendar tomorrow at 3pm"]},
    "slack": {"name": "Slack", "icon": "💬", "kind": "token", "field": "Slack user token (starts with xoxp-)",
              "what": "Send messages to a channel (after you say yes) and catch up on what's new.",
              "try": ["send a slack message to #general saying I'm running late", "what's new in slack #general"],
              "how": ["Go to api.slack.com/apps and press Create New App > From scratch, pick your workspace.",
                      "Open OAuth & Permissions. Under User Token Scopes add: chat:write, channels:read, "
                      "channels:history, groups:read.",
                      "Press Install to Workspace, then copy the User OAuth Token (xoxp-...) and paste it here."]},
    "notion": {"name": "Notion", "icon": "📝", "kind": "token", "field": "Notion integration secret (starts with ntn_ or secret_)",
               "what": "Search your Notion and save notes as new Notion pages.",
               "try": ["search notion for meeting notes", "save to notion: ideas for the launch party"],
               "how": ["Go to notion.so/my-integrations and press New integration (Internal). Copy the secret.",
                       "In Notion, open the page Roxxe may use, press ••• > Connections, and add your integration.",
                       "Paste the secret here."]},
    "discord": {"name": "Discord", "icon": "🎮", "kind": "token", "field": "Discord channel webhook link",
                "what": "Post messages to one Discord channel (after you say yes).",
                "try": ["post to discord: game night is at 8!"],
                "how": ["In Discord, open the channel's settings > Integrations > Webhooks > New Webhook.",
                        "Press Copy Webhook URL and paste it here. Roxxe can only post to that one channel."]},
    "spotify": {"name": "Spotify", "icon": "🎧", "kind": "local",
                "what": "Play music in the Spotify app instead of Apple Music, and say what's playing.",
                "try": ["play lofi beats", "what's playing on spotify"]},
    "reminders_notes": {"name": "Reminders & Notes", "icon": "🗒️", "kind": "local",
                        "what": "Read your reminders and search your notes (Roxxe could already add them).",
                        "try": ["what are my reminders", "search my notes for wifi"]},
}
GOOGLE_HOW = ["Go to console.cloud.google.com, make a project (free), and turn on the Gmail API and Google Calendar API "
              "(APIs & Services > Library).",
              "Open APIs & Services > OAuth consent screen: choose External, fill in the app name, and add your own "
              "Gmail address under Test users.",
              "Open Credentials > Create credentials > OAuth client ID > Desktop app. Copy the Client ID and Client "
              "secret and paste them here.",
              "Press Sign in with Google. Your browser opens Google's own page: you sign in there, not in Roxxe."]


# How the Connected apps page groups them
GROUP_OF = {"gmail": "Email & calendar", "gcal": "Email & calendar", "outlook": "Email & calendar", "outlook_cal": "Email & calendar",
            "slack": "Chat & notes", "discord": "Chat & notes", "notion": "Chat & notes",
            "quickbooks": "Money & sales", "square": "Money & sales", "shopify": "Money & sales", "greviews": "Money & sales",
            "spotify": "On this computer", "reminders_notes": "On this computer"}

# ---- the Keychain ----------------------------------------------------------------------------------------------------
_MEM: dict[str, str] = {}  # only used off macOS (tests)


def _keyring() -> bool:
    """Linux keeps keys in the desktop's password keyring. (Tests keep them in memory.)"""
    import os

    return sys.platform == "linux" and not os.environ.get("ROXXE_KEYS_IN_MEMORY")


def _in_memory() -> bool:
    """Test copies of Roxxe never touch this computer's real keys."""
    import os

    return bool(os.environ.get("ROXXE_KEYS_IN_MEMORY"))


def secret_get(name: str) -> str:
    if _in_memory():
        return _MEM.get(name, "")
    if sys.platform == "win32":
        return winvault.get(name)
    if _keyring():
        return winvault.keyring.get(name)
    if sys.platform != "darwin":
        return _MEM.get(name, "")
    r = subprocess.run(["security", "find-generic-password", "-s", f"Roxxe {name}", "-a", "roxxe", "-w"],
                       capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else ""


def secret_set(name: str, value: str) -> None:
    if _in_memory():
        _MEM[name] = value
        return
    if sys.platform == "win32":
        return winvault.put(name, value)
    if _keyring():
        return winvault.keyring.put(name, value)
    if sys.platform != "darwin":
        _MEM[name] = value
        return
    # -U updates it if it's already there; the value goes in as an argument to the Mac's own tool, never to a file
    r = subprocess.run(["security", "add-generic-password", "-U", "-s", f"Roxxe {name}", "-a", "roxxe", "-w", value],
                       capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("the Keychain didn't save it: " + r.stderr.strip()[:120])


def secret_del(name: str) -> None:
    if _in_memory():
        _MEM.pop(name, None)
        return
    if sys.platform == "win32":
        return winvault.delete(name)
    if _keyring():
        return winvault.keyring.delete(name)
    if sys.platform != "darwin":
        _MEM.pop(name, None)
        return
    subprocess.run(["security", "delete-generic-password", "-s", f"Roxxe {name}", "-a", "roxxe"], capture_output=True)


class ConnectError(RuntimeError):
    pass


# ---- status ----------------------------------------------------------------------------------------------------------
def status(db) -> list[dict]:
    """Every plugin with whether it's connected / on."""
    on = _on_set(db)
    google_ok = bool(secret_get("google_refresh"))
    out = []
    for cid, c in CONNECTORS.items():
        if c["kind"] == "google":
            connected = google_ok and cid in on
        elif c["kind"] == "token":
            connected = bool(secret_get(cid))
        elif c["kind"] == "oauth":
            connected = bizconnect.connected(c["provider"]) and cid in on
        elif cid == "greviews":
            connected = google_ok and cid in on and bool(db.get_setting("google_reviews_scope", False))
        else:
            connected = cid in on
        out.append({"id": cid, **{k: v for k, v in c.items()}, "connected": connected,
                    "how": c.get("how") or (GOOGLE_HOW if c["kind"] == "google" else []),
                    "google_client": bool(google_client()[0]) if c["kind"] == "google" else None, "group": GROUP_OF.get(cid, "Other"),
                    "easy": EASY.get(cid, {}).get("steps"),
                    "account": db.get_setting("google_account", "") if c["kind"] == "google" and connected else ""})
        if c["kind"] == "oauth":
            p = bizconnect.OAUTH[c["provider"]]
            out[-1].update(how=p["how"], oauth_client=bool(bizconnect.client(c["provider"])[0]),
                           needs_secret=not p["public"], provider_name=p["name"],
                           account=db.get_setting("microsoft_account", "") if c["provider"] == "microsoft" and connected else "")
    return out


DEFAULT_ON = {"reminders_notes"}  # your own Mac apps: on unless you turn it off


def _on_set(db) -> set:
    on = set(db.get_setting("connectors_on", []) or [])
    return on | (DEFAULT_ON - set(db.get_setting("connectors_off", []) or []))


def is_on(db, cid: str) -> bool:
    c = CONNECTORS[cid]
    if c["kind"] == "token":
        return bool(secret_get(cid))
    on = cid in _on_set(db)
    if c["kind"] == "oauth":
        return on and bizconnect.connected(c["provider"])
    if cid == "greviews":
        return on and bool(secret_get("google_refresh")) and bool(db.get_setting("google_reviews_scope", False))
    return on and (c["kind"] != "google" or bool(secret_get("google_refresh")))


def set_on(db, cid: str, on: bool) -> None:
    cur = set(db.get_setting("connectors_on", []) or [])
    (cur.add if on else cur.discard)(cid)
    db.set_setting("connectors_on", sorted(cur))
    if cid in DEFAULT_ON:
        off = set(db.get_setting("connectors_off", []) or [])
        (off.discard if on else off.add)(cid)
        db.set_setting("connectors_off", sorted(off))


def check_token(cid: str, value: str) -> str:
    if cid in ("square", "shopify"):
        return bizconnect.check_token(cid, value)
    v = (value or "").strip()
    if cid == "slack" and not re.match(r"^xox[pb]-[\w-]{10,}$", v):
        raise ConnectError("That doesn't look like a Slack token (it starts with xoxp-).")
    if cid == "notion" and not re.match(r"^(?:ntn_|secret_)\w{20,}$", v):
        raise ConnectError("That doesn't look like a Notion secret (it starts with ntn_ or secret_).")
    if cid == "discord" and not re.match(r"^https://(?:\w+\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+$", v):
        raise ConnectError("That doesn't look like a Discord webhook link (https://discord.com/api/webhooks/...).")
    return v


# ---- Easy connect: one button opens the right page, Roxxe spots the key when you copy it ---------------------------
_SLACK_MANIFEST = {
    "display_information": {"name": "Roxxe", "description": "Your Roxxe assistant on this Mac"},
    "oauth_config": {"scopes": {"user": ["chat:write", "channels:read", "channels:history", "groups:read"]}},
    "settings": {"org_deploy_enabled": False, "socket_mode_enabled": False, "token_rotation_enabled": False},
}
EASY = {
    # Slack builds the whole app from this: you only pick your workspace, press Create, Install, then Copy
    "slack": {"open": ["https://api.slack.com/apps?new_app=1&manifest_json="
                       + __import__("urllib.parse").parse.quote(json.dumps(_SLACK_MANIFEST))],
              "steps": ["Pick your workspace, press Next, then Create.",
                        "Press Install to Workspace, then Allow.",
                        "Under OAuth Tokens, press Copy next to the User OAuth Token. Roxxe connects by itself."],
              "find": {"slack": r"xoxp-[\w-]{20,}"}},
    "notion": {"open": ["https://www.notion.so/profile/integrations/form/new-integration"],
               "steps": ["Name it Roxxe, pick your workspace, press Save.",
                         "Press Show next to the secret, then Copy. Roxxe connects by itself.",
                         "In Notion, on a page Roxxe may use: ••• > Connections > Roxxe."],
               "find": {"notion": r"(?:ntn_|secret_)[A-Za-z0-9]{20,}"}},
    "discord": {"open": [],
                "steps": ["In Discord, right-click your channel > Edit Channel > Integrations > Webhooks > New Webhook.",
                          "Press Copy Webhook URL. Roxxe connects by itself."],
                "find": {"discord": r"https://(?:\w+\.)?discord(?:app)?\.com/api/webhooks/\d+/[\w-]+"}},
    "gmail": {"open": ["https://console.cloud.google.com/flows/enableapi?apiid=gmail.googleapis.com,calendar-json.googleapis.com",
                       "https://console.cloud.google.com/auth/clients/create"],
              "steps": ["On the first page, press Next and Enable (make a free project if it asks).",
                        "If Google asks you to set up the app first: name it Roxxe, choose External, and add your own "
                        "Gmail address as a test user.",
                        "On the second page choose Desktop app, press Create, then copy the Client ID, then the "
                        "Client secret. Roxxe catches both.",
                        "Google's sign-in page opens: sign in there (Roxxe never sees your password)."],
              "find": {"google_client_id": r"[\w-]+\.apps\.googleusercontent\.com",
                       "google_client_secret": r"GOCSPX-[\w-]{20,}"}},
}


def clipboard_text() -> str:
    if sys.platform in ("win32", "linux"):
        from companion.pcsys import system as winsys

        try:
            return "" if winsys.clipboard_is_secret() else (winsys.clipboard_text() or "")[:4000]
        except OSError:
            return ""
    if sys.platform != "darwin":
        return ""
    try:
        return subprocess.run(["pbpaste"], capture_output=True, text=True, timeout=3).stdout[:4000]
    except Exception:  # noqa: BLE001
        return ""


def spot_keys(cid: str, text: str) -> dict:
    """The keys for this service found in some copied text (only text that looks exactly like one)."""
    found = {}
    for name, pat in EASY.get(cid, {}).get("find", {}).items():
        m = re.search(pat, text or "")
        if m:
            found[name] = m.group(0)
    return found


# ---- Google sign-in (your browser, Google's page; Roxxe gets a key that it keeps in the Keychain) ------------------
_PENDING: dict[str, dict] = {}


def google_client() -> tuple[str, str]:
    """(client id, client secret): the person's own if they pasted one, else Roxxe's shared registration."""
    own = secret_get("google_client_id")
    return (own, secret_get("google_client_secret") or "") if own else bizconnect.GOOGLE_CLIENT


def google_auth_url(redirect: str, reviews: bool = False) -> str:
    cid = google_client()[0]
    if not cid:
        raise ConnectError("Paste your Google Client ID and secret first.")
    state = secrets.token_urlsafe(24)
    verifier = secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    _PENDING[state] = {"verifier": verifier, "redirect": redirect, "at": time.time(), "reviews": reviews}
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode({
        "client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": " ".join(GOOGLE_SCOPES + ([bizconnect.REVIEWS_SCOPE] if reviews else [])),
        "access_type": "offline", "prompt": "consent", "state": state, "code_challenge": challenge,
        "code_challenge_method": "S256"})


async def google_finish(db, state: str, code: str) -> str:
    p = _PENDING.pop(state or "", None)
    if not p or time.time() - p["at"] > 900:
        raise ConnectError("That sign-in link expired. Press Sign in with Google again.")
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post("https://oauth2.googleapis.com/token", data={
            "code": code, "client_id": google_client()[0], "client_secret": google_client()[1],
            "redirect_uri": p["redirect"], "grant_type": "authorization_code", "code_verifier": p["verifier"]})
    data = r.json()
    if r.status_code != 200 or not data.get("refresh_token"):
        raise ConnectError("Google didn't finish the sign-in: " + str(data.get("error_description") or data.get("error")))
    secret_set("google_refresh", data["refresh_token"])
    _TOKEN.update({"value": data["access_token"], "until": time.time() + int(data.get("expires_in", 3000)) - 60})
    for cid in ("gmail", "gcal"):
        set_on(db, cid, True)
    if p.get("reviews") and "business.manage" in str(data.get("scope", "business.manage")):
        db.set_setting("google_reviews_scope", True)
        set_on(db, "greviews", True)
    try:
        prof = await google_get("https://gmail.googleapis.com/gmail/v1/users/me/profile")
        db.set_setting("google_account", prof.get("emailAddress", ""))
    except Exception:  # noqa: BLE001
        pass
    return db.get_setting("google_account", "") or "your Google account"


def google_disconnect(db) -> None:
    secret_del("google_refresh")
    _TOKEN.clear()
    for cid in ("gmail", "gcal", "greviews"):
        set_on(db, cid, False)
    db.set_setting("google_account", "")
    db.set_setting("google_reviews_scope", False)


_TOKEN: dict = {}


async def _google_token() -> str:
    if _TOKEN.get("value") and _TOKEN.get("until", 0) > time.time():
        return _TOKEN["value"]
    refresh = secret_get("google_refresh")
    if not refresh:
        raise ConnectError("Google isn't connected yet. Open Connected apps and press Sign in with Google.")
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post("https://oauth2.googleapis.com/token", data={
            "client_id": google_client()[0], "client_secret": google_client()[1],
            "refresh_token": refresh, "grant_type": "refresh_token"})
    data = r.json()
    if r.status_code != 200:
        raise ConnectError("Google sign-in expired. Open Connected apps and sign in with Google again.")
    _TOKEN.update({"value": data["access_token"], "until": time.time() + int(data.get("expires_in", 3000)) - 60})
    return _TOKEN["value"]


async def google_get(url: str, params: dict | None = None) -> dict:
    tok = await _google_token()
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get(url, params=params, headers={"Authorization": f"Bearer {tok}"})
    if r.status_code >= 400:
        raise ConnectError(f"Google said no ({r.status_code}).")
    return r.json()


async def google_post(url: str, body: dict) -> dict:
    tok = await _google_token()
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(url, json=body, headers={"Authorization": f"Bearer {tok}"})
    if r.status_code >= 400:
        raise ConnectError(f"Google said no ({r.status_code}).")
    return r.json()


# ---- Gmail ---------------------------------------------------------------------------------------------------------
GMAIL = "https://gmail.googleapis.com/gmail/v1/users/me"


def _header(msg: dict, name: str) -> str:
    for h in msg.get("payload", {}).get("headers", []):
        if h.get("name", "").lower() == name.lower():
            return h.get("value", "")
    return ""


async def gmail_list(query: str = "is:unread in:inbox", n: int = 8) -> list[dict]:
    got = await google_get(f"{GMAIL}/messages", {"q": query, "maxResults": n})
    ids = [m["id"] for m in got.get("messages", [])][:n]

    async def one(mid):
        m = await google_get(f"{GMAIL}/messages/{mid}", {"format": "metadata",
                                                         "metadataHeaders": ["From", "Subject", "Date", "To"]})
        return {"id": mid, "from": _header(m, "From"), "to": _header(m, "To"), "subject": _header(m, "Subject"),
                "date": _header(m, "Date"), "snippet": m.get("snippet", "")}

    return list(await asyncio.gather(*(one(i) for i in ids)))


def sender_name(frm: str) -> str:
    m = re.match(r'^\s*"?([^"<]+?)"?\s*<', frm or "")
    return m.group(1).strip() if m else (frm or "").strip()


def show_emails(mails: list[dict], title: str) -> str:
    if not mails:
        return title.split("\n")[0].replace("**", "").rstrip(":") + ": none."
    lines = [title, ""]
    for i, m in enumerate(mails, 1):
        snip = re.sub(r"\s+", " ", m.get("snippet", ""))[:110]
        lines.append(f"{i}. **{sender_name(m['from'])}**: {m['subject'] or '(no subject)'}" + (f" — {snip}" if snip else ""))
    return "\n".join(lines)


async def gmail_address_for(name: str) -> str:
    """'sam' -> the email address of someone you've emailed with of that name."""
    if "@" in name:
        return name.strip()
    for q in (f"from:{name}", f"to:{name}"):
        try:
            for m in await gmail_list(q, 5):
                for field in (m["from"], m["to"]):
                    for part in field.split(","):
                        if name.lower().split()[0] in part.lower():
                            a = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", part)
                            if a:
                                return a.group(0)
        except ConnectError:
            raise
        except Exception:  # noqa: BLE001
            continue
    return ""


def _raw(to: str, subject: str, body: str) -> str:
    msg = MIMEText(body, "plain", "utf-8")
    msg["To"] = to
    msg["Subject"] = subject
    return base64.urlsafe_b64encode(msg.as_bytes()).decode()


async def gmail_draft(to: str, subject: str, body: str) -> str:
    d = await google_post(f"{GMAIL}/drafts", {"message": {"raw": _raw(to, subject, body)}})
    return d.get("id", "")


async def gmail_send_draft(draft_id: str) -> None:
    await google_post(f"{GMAIL}/drafts/send", {"id": draft_id})


# ---- Google Calendar -----------------------------------------------------------------------------------------------
GCAL = "https://www.googleapis.com/calendar/v3/calendars/primary/events"


async def gcal_events(day: dt.date, days: int = 1) -> list[dict]:
    start = dt.datetime.combine(day, dt.time.min).astimezone()
    end = start + dt.timedelta(days=days)
    got = await google_get(GCAL, {"timeMin": start.isoformat(), "timeMax": end.isoformat(), "singleEvents": "true",
                                  "orderBy": "startTime", "maxResults": 25})
    out = []
    for e in got.get("items", []):
        s = e.get("start", {})
        when = s.get("dateTime") or s.get("date", "")
        out.append({"title": e.get("summary", "(no title)"), "start": when, "all_day": "date" in s and "dateTime" not in s,
                    "where": e.get("location", "")})
    return out


def show_events(events: list[dict], label: str) -> str:
    if not events:
        return f"Nothing on your Google Calendar {label}."
    lines = [f"**Your Google Calendar {label}:**", ""]
    for e in events:
        if e["all_day"]:
            t = "All day"
        else:
            try:
                t = dt.datetime.fromisoformat(e["start"].replace("Z", "+00:00")).astimezone().strftime("%-I:%M %p")
            except ValueError:
                t = e["start"]
        lines.append(f"- **{t}**: {e['title']}" + (f" ({e['where']})" if e["where"] else ""))
    return "\n".join(lines)


async def gcal_add(title: str, start: dt.datetime, minutes: int = 60) -> str:
    start = start.astimezone()
    body = {"summary": title, "start": {"dateTime": start.isoformat()},
            "end": {"dateTime": (start + dt.timedelta(minutes=minutes)).isoformat()}}
    e = await google_post(GCAL, body)
    return e.get("htmlLink", "")


# ---- Slack -----------------------------------------------------------------------------------------------------------
async def _slack(method: str, params: dict, post: bool = False) -> dict:
    tok = secret_get("slack")
    if not tok:
        raise ConnectError("Slack isn't connected yet. Open Connected apps to connect it.")
    async with httpx.AsyncClient(timeout=20) as c:
        url = f"https://slack.com/api/{method}"
        h = {"Authorization": f"Bearer {tok}"}
        r = await (c.post(url, json=params, headers=h) if post else c.get(url, params=params, headers=h))
    data = r.json()
    if not data.get("ok"):
        raise ConnectError(f"Slack said: {data.get('error', 'no')}")
    return data


async def slack_channel_id(name: str) -> str:
    name = name.lstrip("#").lower()
    cursor = ""
    for _ in range(5):
        data = await _slack("conversations.list", {"limit": 200, "types": "public_channel,private_channel",
                                                   **({"cursor": cursor} if cursor else {})})
        for ch in data.get("channels", []):
            if ch.get("name", "").lower() == name:
                return ch["id"]
        cursor = data.get("response_metadata", {}).get("next_cursor", "")
        if not cursor:
            break
    raise ConnectError(f"I couldn't find a Slack channel called #{name}.")


async def slack_send(channel: str, text: str) -> None:
    await _slack("chat.postMessage", {"channel": await slack_channel_id(channel), "text": text}, post=True)


async def slack_recent(channel: str, n: int = 8) -> list[str]:
    data = await _slack("conversations.history", {"channel": await slack_channel_id(channel), "limit": n})
    return [re.sub(r"\s+", " ", m.get("text", ""))[:200] for m in reversed(data.get("messages", [])) if m.get("text")]


# ---- Notion ----------------------------------------------------------------------------------------------------------
async def _notion(path: str, body: dict) -> dict:
    tok = secret_get("notion")
    if not tok:
        raise ConnectError("Notion isn't connected yet. Open Connected apps to connect it.")
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(f"https://api.notion.com/v1/{path}", json=body,
                         headers={"Authorization": f"Bearer {tok}", "Notion-Version": "2022-06-28"})
    data = r.json()
    if r.status_code >= 400:
        raise ConnectError(f"Notion said: {data.get('message', r.status_code)}")
    return data


def _notion_title(page: dict) -> str:
    for prop in (page.get("properties") or {}).values():
        if prop.get("type") == "title":
            return "".join(t.get("plain_text", "") for t in prop.get("title", [])) or "(untitled)"
    return "".join(t.get("plain_text", "") for t in page.get("title", [])) or "(untitled)"


async def notion_search(query: str, n: int = 8) -> list[dict]:
    data = await _notion("search", {"query": query, "page_size": n})
    return [{"title": _notion_title(p), "url": p.get("url", "")} for p in data.get("results", [])]


async def notion_save(title: str, text: str) -> str:
    """A new page inside the first page you shared with Roxxe."""
    pages = (await _notion("search", {"filter": {"property": "object", "value": "page"}, "page_size": 5})).get("results", [])
    parent = next((p for p in pages if p.get("parent", {}).get("type") in ("workspace", "page_id")), None)
    if not parent:
        raise ConnectError("Roxxe can't see any Notion page yet. In Notion, open a page, press ••• > Connections and "
                           "add your integration.")
    blocks = [{"object": "block", "type": "paragraph",
               "paragraph": {"rich_text": [{"type": "text", "text": {"content": para[:1900]}}]}}
              for para in [p for p in (text or "").split("\n") if p.strip()][:90]]
    page = await _notion("pages", {"parent": {"page_id": parent["id"]},
                                   "properties": {"title": {"title": [{"text": {"content": title[:200]}}]}},
                                   "children": blocks})
    return page.get("url", "")


# ---- Discord (one channel's webhook) ---------------------------------------------------------------------------------
async def discord_post(text: str) -> None:
    hook = secret_get("discord")
    if not hook:
        raise ConnectError("Discord isn't connected yet. Open Connected apps to connect it.")
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(hook, json={"content": text[:1900], "allowed_mentions": {"parse": []}})
    if r.status_code >= 400:
        raise ConnectError(f"Discord said no ({r.status_code}).")


# ---- on this Mac: Spotify, Reminders, Notes -------------------------------------------------------------------------
async def osa(script: str, *args: str, timeout: int = 30) -> str:
    if sys.platform != "darwin":
        raise ConnectError("That needs a Mac.")
    r = await asyncio.to_thread(subprocess.run, ["osascript", "-", *args], input=script, capture_output=True, text=True,
                                timeout=timeout)
    if r.returncode != 0:
        err = r.stderr.strip()
        if "-1743" in err or "Not authorized" in err:
            raise ConnectError("macOS hasn't let Roxxe use that app yet: System Settings > Privacy & Security > "
                               "Automation, then turn it on under Roxxe.")
        raise ConnectError(err.split("execution error:")[-1].strip()[:160] or "The app didn't answer.")
    return r.stdout.strip()


async def spotify_now() -> str:
    out = await osa('''if application "Spotify" is running then
    tell application "Spotify"
        if player state is stopped then return ""
        return (name of current track) & " — " & (artist of current track) & "|" & (player state as text)
    end tell
end if
return ""''')
    if not out:
        return "Nothing is playing on Spotify right now."
    song, _, st = out.rpartition("|")
    return f"🎧 {'Playing' if st == 'playing' else 'Paused'} on Spotify: **{song}**."


async def reminders_open(n: int = 15) -> list[str]:
    if sys.platform != "darwin":
        return [pcreminders.label(r) for r in await asyncio.to_thread(pcreminders.open_ones)][:n]
    out = await osa('''tell application "Reminders"
    set AppleScript's text item delimiters to linefeed
    return (name of (reminders whose completed is false)) as text
end tell''', timeout=45)
    return [x for x in out.splitlines() if x.strip()][:n]


async def notes_search(q: str, n: int = 8) -> list[str]:
    out = await osa('''on run argv
    set q to item 1 of argv
    tell application "Notes"
        set out to ""
        set c to 0
        repeat with nt in (notes whose name contains q or plaintext contains q)
            if name of container of nt is not "Recently Deleted" then
                set out to out & (name of nt) & linefeed
                set c to c + 1
            end if
            if c ≥ 8 then exit repeat
        end repeat
        return out
    end tell
end run''', q, timeout=45)
    return [x for x in out.splitlines() if x.strip()][:n]



async def calendar_local(day: dt.date, days: int = 1) -> list[dict]:
    """Events from the Mac's Calendar app (every account you added there: iCloud, Google, Outlook...)."""
    start = dt.datetime.combine(day, dt.time.min)
    out = await osa('''on run argv
    set d0 to (current date)
    set year of d0 to (item 1 of argv as integer)
    set month of d0 to (item 2 of argv as integer)
    set day of d0 to (item 3 of argv as integer)
    set time of d0 to 0
    set d1 to d0 + (item 4 of argv as integer) * days
    set out to ""
    tell application "Calendar"
        repeat with c in (calendars whose writable is true and name is not "Scheduled Reminders")
            try
                repeat with e in (every event of c whose start date ≥ d0 and start date < d1)
                    set out to out & (summary of e) & "|" & ((start date of e) as «class isot» as string) & "|" & (allday event of e as string) & linefeed
                end repeat
            end try
        end repeat
    end tell
    return out
end run''', str(start.year), str(start.month), str(start.day), str(days), timeout=40)
    events = []
    for ln in out.splitlines():
        p = ln.split("|")
        if len(p) >= 3 and p[0].strip():
            events.append({"title": p[0].strip(), "start": p[1].strip(), "all_day": p[2].strip() == "true", "where": ""})
    events.sort(key=lambda e: e["start"])
    return events


# the business plugins (Outlook, QuickBooks, Square, Shopify, Google reviews) live in bizconnect.py
from . import bizconnect  # noqa: E402

CONNECTORS.update(bizconnect.CONNECTORS)
