"""Roxxe Pi Hub: FastAPI app serving the chat UI, REST API and WebSocket."""
from __future__ import annotations

import asyncio
import base64
import hashlib
import hmac
import html
import json
import logging
import mimetypes
import os
import re
import secrets
import subprocess
import sys
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, Request, UploadFile, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from click_protocol import winfix
from pydantic import BaseModel

from . import business, dictation, team
from .audit import AuditLog
from .config import APP_DIR, load_config
from .db import Database
from .extract import extract_text, is_image
from .images import ImageService
from .llm import LocalOllama, PcBackend
from .memory import CATEGORIES, Memory
from .orchestrator import Orchestrator, TurnState
from .pc_link import Identity, Pairing, PcError, PcLink
from .permissions import ConfirmationBroker, Permissions

logging.basicConfig(level=os.environ.get("CLICK_LOG_LEVEL", "INFO"),
                    format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("click")

DEFAULT_SETTINGS = {
    "assistant_name": "Roxxe",
    "theme": "system",            # system | light | dark
    "accent_color": "#4c8dff",    # Roxxe blue
    "chat_style": "bubbles",      # bubbles | minimal
    "font_size": "medium",        # small | medium | large
    "cursor_color": "#6d5dfc",
    "cursor_style": "arrow",      # arrow | dot | ring
    "cursor_label": "Roxxe",
    "screenshot_history": False,
    "watch_interval_s": 30,
    # more ways to make Roxxe yours (Settings > Appearance, Chat, Side menu, Personality)
    "font_family": "system",      # system | rounded | serif | mono
    "density": "comfortable",     # comfortable | compact
    "corners": "round",           # round | soft | square
    "message_width": "normal",    # normal | wide
    "home_greeting": True,        # "Good morning, Jaxon" and the orb on a new chat
    "home_suggestions": True,     # the three quick ideas under the message box
    "answer_details": True,       # "Roxxe · 704 ms" under answers
    "answer_ratings": True,       # thumbs under answers
    "send_key": "enter",          # enter | cmd_enter
    "menu_hidden": [],
    "dictation_button": True,     # the dictation pill at the bottom of the screen
    "dictation_shortcut": "ctrl_opt_space",   # the dictation key: hold to talk, double-press for hands-free
    "dictation_custom": {},                   # your own key, when dictation_shortcut is "custom"
    "dictation_style": "clean",   # clean (tidy up) or exact (just what you said)            # side menu pages you don't want to see
    "reduce_motion": False,
    "answer_length": "normal",    # short | normal | detailed
    "tone": "friendly",           # friendly | professional | casual
    "emoji": False,
    "smart_answers": False,       # explanations and stories on the biggest model: better words, 10 s or more to start
}
SETTING_CHOICES = {"theme": {"system", "light", "dark"}, "chat_style": {"bubbles", "minimal"}, "font_size": {"small", "medium", "large"},
                   "cursor_style": {"arrow", "dot", "ring"}, "font_family": {"system", "rounded", "serif", "mono"},
                   "density": {"comfortable", "compact"}, "corners": {"round", "soft", "square"}, "message_width": {"normal", "wide"},
                   "send_key": {"enter", "cmd_enter"}, "dictation_style": {"clean", "exact"}, "dictation_shortcut": {"ctrl_opt_space", "ctrl_opt_d", "right_option", "fn", "custom", "off"}, "answer_length": {"short", "normal", "detailed"},
                   "tone": {"friendly", "professional", "casual"}}
MAX_UPLOAD_BYTES = 25 * 1024 * 1024


class Services:
    """Everything the app needs, created once at startup."""

    def __init__(self, cfg):
        self.cfg = cfg
        self.db = Database(cfg.db_path, cfg.db_key, cfg.allow_unencrypted)
        self.audit = AuditLog(self.db)
        self.permissions = Permissions(self.db)
        self.broker = ConfirmationBroker()
        self.turns: set = set()  # (task, TurnState) of every answer being worked on, so Stop can end them all
        self.identity = Identity(cfg.tls_dir)
        self.pairing = Pairing(self.db, self.identity, self.audit)
        self.link = PcLink(cfg, self.db, self.audit, self.identity)
        self.pi_backend = LocalOllama(cfg.ollama_url, cfg.fallback_model, cfg.embed_model, cfg.request_timeout_s)
        self.pc_backend = PcBackend(self.link)
        self.memory = Memory(self.db, self.audit, self.pi_backend.embed)
        try:
            self.memory.drop_unsaid_once()
        except Exception:  # noqa: BLE001
            log.warning("memory check", exc_info=True)
        self.images = ImageService(cfg, self.db, self.audit, self.link, self.permissions)
        if self.db.get_setting("assistant_name", None) in ("Click", "Clicky"):
            self.db.set_setting("assistant_name", "Roxxe")  # the app was renamed: Click is now Roxxe
        self.orchestrator = Orchestrator(self)
        self.team_server = team.TeamServer(self.db)  # Roxxe for Business: the owner's team door on the office Wi-Fi

        async def suggest(offer: dict) -> None:  # a suggestion card on the Mac (cards.py)
            if self.link.connected:
                try:
                    await self.link.send_event("system", "suggest", offer)
                except Exception:  # noqa: BLE001
                    pass
        self.memory.suggest = suggest

        def someone_asks(name: str) -> None:  # a new person nearby pressed Ask to join: tell the manager
            async def tell():
                await self._broadcast({"type": "asking", "name": name})
                await suggest({"kind": "team", "say": f"{name} is nearby and wants to join your team. Open the Control Center to answer.",
                               "label": "", "question": "", "info": ""})
            self._asks = asyncio.get_running_loop().create_task(tell())
        from . import nearby
        nearby.ON_ASK = someone_asks

        def someone_left(name: str) -> None:  # someone on the team started Roxxe over: tell the manager
            async def tell():
                await self._broadcast({"type": "left_team", "name": name})
                await suggest({"kind": "team", "say": f"{name} started Roxxe over, so they're off your team. Open the Control Center to decide about their seat.",
                               "label": "", "question": "", "info": ""})
            self._left = asyncio.get_running_loop().create_task(tell())
        from . import startover
        startover.ON_LEFT = someone_left
        self.sockets: set[WebSocket] = set()
        self.watchers: dict = {}    # conversation id -> windows showing it (to mirror an answer still coming in)
        self.live_turns: dict = {}  # conversation id -> the answer being written right now
        self.socket_locks: dict[WebSocket, asyncio.Lock] = {}
        self.broadcast = self._broadcast
        self.images.broadcast = self._broadcast

    def settings(self) -> dict:
        saved = self.db.get_setting("ui_settings", {})
        return {**DEFAULT_SETTINGS, **saved}

    async def send_to(self, ws: WebSocket, event: dict) -> None:
        lock = self.socket_locks.setdefault(ws, asyncio.Lock())
        async with lock:
            try:
                await ws.send_text(json.dumps(event))
            except Exception:  # noqa: BLE001 - socket closed
                pass

    async def _broadcast(self, event: dict) -> None:
        for ws in list(self.sockets):
            await self.send_to(ws, event)

    def status(self) -> dict:
        st = self.link.status()
        s = self.settings()
        return {
            "type": "status",
            "pc": st,
            "answering_model": (st["capabilities"].get("models", {}).get("chat") if st["connected"]
                                else self.cfg.fallback_model),
            "answering_source": "pc" if st["connected"] else "pi",
            "watch_mode": self.permissions.enabled("watch_mode"),
            "paused": self.permissions.paused,
            "memory_paused": not self.permissions.enabled("memory_saving"),
            "encrypted": self.db.encrypted,
            "settings": s,
        }

    async def narrate(self, text: str) -> None:
        """Show what Roxxe is doing as a caption next to its cursor on the computer."""
        try:
            await self.link.send_event("cursor", "narrate", {"text": text})
        except Exception:  # noqa: BLE001 - narration is best-effort
            pass

    def save_screenshot(self, image_b64: str) -> None:
        if self.settings().get("screenshot_history"):
            name = f"{int(time.time())}-{uuid.uuid4().hex[:6]}.webp"
            (self.cfg.screens_dir / name).write_bytes(base64.b64decode(image_b64))

    async def push_settings_to_pc(self) -> None:
        s = self.settings()
        try:
            await self.link.send_event("system", "settings", {
                "cursor_color": s["cursor_color"], "cursor_style": s["cursor_style"],
                "cursor_label": s["cursor_label"] or s["assistant_name"],
                "watch_mode": self.permissions.enabled("watch_mode"), "paused": self.permissions.paused,
                "hidden_patterns": business.patterns(self.db),  # Roxxe for Business: don't suggest hidden features
                "dictation_button": bool(s.get("dictation_button", True)),
                "dictation_shortcut": str(s.get("dictation_shortcut") or "ctrl_opt_space"),
                "dictation_custom": s.get("dictation_custom") or {},
            })
        except Exception:  # noqa: BLE001
            pass


# ---- login (UI password = the passphrase chosen at install) ---------------------------------------
def _ui_hash() -> str | None:
    cred_dir = os.environ.get("CREDENTIALS_DIRECTORY")
    if cred_dir and (Path(cred_dir) / "uihash").exists():
        return (Path(cred_dir) / "uihash").read_text().strip()
    return os.environ.get("CLICK_UI_HASH") or None


def check_password(password: str, stored: str) -> bool:
    # format: scrypt$<salt hex>$<hash hex>
    try:
        _, salt_hex, hash_hex = stored.split("$")
        digest = hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt_hex), n=2**14, r=8, p=1, dklen=32)
        return hmac.compare_digest(digest.hex(), hash_hex)
    except (ValueError, TypeError):
        return False


services: Services | None = None
UI_HASH = _ui_hash()
# what still works while Roxxe is signed out: the sign-in screen itself and the Mac app's "are you there?"
LOCKED_OK = {"/api/signin", "/api/signin/reset", "/api/company", "/api/business", "/api/settings", "/api/status",
             "/api/login", "/api/pair/complete"}
SIGN_IN_PATHS = {"/api/signin", "/api/signin/reset", "/api/login", "/api/pair/complete"}
OPEN_PATHS = {"/api/connectors/google/callback", "/oauth", "/login", "/api/login", "/api/pair/complete", "/manifest.json", "/favicon.svg"}


def _valid_session(token: str | None) -> bool:
    if not UI_HASH:
        return True
    if not token or not services:
        return False
    sessions = services.db.get_setting("ui_sessions", {})
    expires = sessions.get(hashlib.sha256(token.encode()).hexdigest())
    return bool(expires and expires > time.time())


# ---- background loops ---------------------------------------------------------------------------------
async def watch_loop(s: Services) -> None:
    """Watch mode: low-frequency snapshots to keep context. The PC shows an indicator while it's on."""
    while True:
        interval = max(10, int(s.settings().get("watch_interval_s", 30)))
        await asyncio.sleep(interval)
        if not (s.permissions.enabled("watch_mode") and s.permissions.enabled("screen_reading") and s.link.connected):
            continue
        try:
            res = await s.link.request("screen", "capture", {"target": "active_window", "watch": True}, timeout=30)
            desc = await s.link.request("inference", "describe", {
                "image_b64": res["image_b64"], "mime": "image/webp",
                "prompt": "In 2-4 short sentences: which app is open and what is the user doing? "
                          "Include exact text of any visible error."}, timeout=120)
            s.orchestrator.screen_context = {"text": desc.get("text", ""), "at": time.time()}
            s.audit.log("screen", "watch_snapshot", desc.get("text", "")[:300])
            s.save_screenshot(res["image_b64"])
        except PcError as exc:
            log.info("watch snapshot failed: %s", exc)
        except Exception:  # noqa: BLE001
            log.exception("watch loop error")


async def bots_loop(s: Services) -> None:
    """Runs bots whose time has come, and re-sends the bot list whenever the Mac (re)connects (for the mini orbs)."""
    was, tick = False, 0
    while True:
        await asyncio.sleep(15)
        tick += 1
        try:
            now = s.link.connected
            if now and not was:
                await s.orchestrator._bots_changed()
            was = now
            if tick % 4 == 0:
                await s.orchestrator.run_scheduled_bots()
        except Exception:  # noqa: BLE001
            log.exception("bots loop error")


async def consolidation_loop(s: Services) -> None:
    while True:
        await asyncio.sleep(3600)
        last = s.db.get_setting("last_consolidation", 0)
        if time.time() - last > 7 * 86400 and s.permissions.enabled("memory_saving"):
            try:
                backend = s.pc_backend if s.link.connected else s.pi_backend
                await s.memory.consolidate(backend)
            except Exception:  # noqa: BLE001
                log.exception("consolidation failed")


_STOP_RE = re.compile(r"^(?:(?:ok(?:ay)?|no+|wait|hey|omg|yo|please|just|can you|roxxe|roxy)[, !]+)*(?:s+t+o+p+(?:\s+s+t+o+p+)*|stop (?:it|that|this|everything|all|now|right now|talking|typing|writing|going|working|"
                      r"doing (?:that|this|it)|what (?:you'?re|ur|your|you are) doing|the (?:task|answer|job))|cancel|cancel (?:it|that|this|everything|all)|abort|nvm|"
                      r"never ?mind|halt|enough|that'?s enough|quit it|knock it off|cut it out|shut up|be quiet|hush|hold on|hold up|wait|forget (?:it|about it|that)|"
                      r"do ?n'?t do (?:that|it|this)|no do ?n'?t)(?:[, ]+(?:please|now|pls|roxxe|roxy))*[ .!]*$", re.I)


def _lesson_cmd(text: str) -> str | None:
    t = re.sub(r"[^a-z ]", "", text.lower()).strip()
    t = re.sub(r"^(?:ok(?:ay)?|alright|clicky|roxxe|roxy|roxie|roxi|rocksy)\s+", "", t)
    if re.fullmatch(r"(?:next|next step|done|got it|i did it|did it|ok next|continue|keep going|move on|whats next)"
                    r"(?: please)?", t):
        return "next"
    if re.fullmatch(r"(?:back|go back|previous|previous step)(?: please)?", t):
        return "back"
    if re.fullmatch(r"(?:repeat|repeat that|again|say that again|show me again)(?: please)?", t):
        return "repeat"
    if re.fullmatch(r"(?:stop the lesson|end the lesson|quit the lesson|exit)", t):
        return "stop"
    return None


async def stop_all_turns(s, tell_pc: bool = True) -> None:
    """Stop means stop: every answer being written, every task and lesson, on the computer too."""
    turns = list(getattr(s, "turns", set()))
    for _task, st in turns:
        st.cancel.set()
    s.broker.deny_all()
    if tell_pc and s.link.connected:
        try:
            await s.link.send_event("system", "stop_all", {})
        except Exception:  # noqa: BLE001
            pass
    await asyncio.sleep(0.3)  # let a streaming answer end politely, then cut whatever is still running
    for task, _st in turns:
        if not task.done():
            task.cancel()


@asynccontextmanager
async def lifespan(app: FastAPI):
    global services
    cfg = load_config()
    from .profiling import install as _profile

    _profile()
    services = Services(cfg)
    s = services

    from . import quiet

    main_loop = asyncio.get_running_loop()
    quiet.on_wake(lambda: main_loop.call_soon_threadsafe(
        lambda: s.orchestrator._spawn(s.orchestrator.warm_instructions(woke=True))))

    def on_status():
        asyncio.create_task(s._broadcast(s.status()))
        if s.link.connected:
            asyncio.create_task(s.push_settings_to_pc())
            asyncio.create_task(s.images.process_queue())
            asyncio.create_task(s.orchestrator.warm_instructions())  # so even the first question is quick

    def on_kill(payload):
        s.permissions.set_paused(True)
        s.broker.deny_all()
        s.audit.log("permission", "kill_switch", f"Stopped from the computer ({payload.get('reason', 'hotkey')})")
        asyncio.create_task(s._broadcast(s.status()))
        asyncio.create_task(s._broadcast({"type": "notice", "text": "Stopped: the kill switch was pressed on your computer. "
                                                                     "Everything is paused."}))

    def on_pause(payload):
        s.permissions.set_paused(bool(payload.get("paused")))
        s.audit.log("permission", "pause" if payload.get("paused") else "resume", "from the computer's tray icon")
        asyncio.create_task(s._broadcast(s.status()))

    s.link.status_listeners.append(on_status)
    def on_capabilities(payload):
        s.link.capabilities = payload
        asyncio.create_task(s._broadcast(s.status()))

    s.link.event_handlers["system.kill"] = on_kill
    s.link.event_handlers["system.pause"] = on_pause
    s.link.event_handlers["system.capabilities"] = on_capabilities

    def on_seen(payload):
        """Screen memory: a note of what was on screen (only sent when the user turned it on)."""
        async def store():
            await s.memory.add_screen_note(payload)
        asyncio.create_task(store())

    s.link.event_handlers["system.seen"] = on_seen
    # a call the user said yes to summarizing (pc-companion calls.py): write the summary, save it, show it
    def on_clipboard(payload):
        """Smart clipboard: something was copied (never secrets: checked on the Mac and again here)."""
        from .memory import looks_sensitive

        text = str(payload.get("text", ""))[:4000]
        if not text.strip() or looks_sensitive(text) or not s.permissions.enabled("memory_saving"):
            return
        last = s.db.one("SELECT text FROM clipboard ORDER BY id DESC LIMIT 1")
        if last and last["text"] == text:
            return
        s.db.execute("INSERT INTO clipboard(kind, text, app, created_at) VALUES (?, ?, ?, ?)",
                     (str(payload.get("kind", "text"))[:10], text, str(payload.get("app", ""))[:80],
                      float(payload.get("at") or time.time())))
        old = s.db.query("SELECT id FROM clipboard ORDER BY id DESC LIMIT 1 OFFSET 500")
        if old:
            s.db.execute("DELETE FROM clipboard WHERE id <= ?", (old[0]["id"],))

    s.link.event_handlers["system.clipboard"] = on_clipboard

    # News alerts: checked quietly in the background; only important stories reach the person (newswatch.py)
    from .newswatch import NewsWatch

    async def news_model(prompt: str) -> str:
        from .newswatch import JUDGE_SCHEMA

        return await s.orchestrator._small_model(prompt, 300, role="medium", fmt=JUDGE_SCHEMA)

    async def news_alert(item: dict) -> None:
        payload = {"title": item["title"], "link": item["link"], "source": item.get("source", ""),
                   "topic": item.get("topic", "")}
        # a small banner that fades by itself (never added to a chat, never switches the window away from Home)
        await s._broadcast({"type": "toast", "text": item["title"], "label": "Breaking news",
                            "link": item.get("link", "")})
        await send_news(payload)

    pending_news: list[dict] = []

    async def send_news(payload: dict) -> None:
        """To the Mac's card. If the Mac link is down this moment, it's kept and sent as soon as it's back
        (a story it found must always reach you)."""
        if payload:
            pending_news.append(payload)
        while pending_news and s.link.connected:
            try:
                await s.link.send_event("system", "news_alert", pending_news[0])
            except Exception:
                return
            pending_news.pop(0)

    async def news_retry() -> None:
        while True:
            await asyncio.sleep(5)
            if pending_news:
                await send_news({})

    asyncio.ensure_future(news_retry())
    s.news = NewsWatch(s.db, news_model, news_alert)
    s.news.start()
    s.link.event_handlers["system.news_cmd"] = lambda payload: asyncio.ensure_future(
        s.orchestrator.news_command(str(payload.get("text", ""))))
    s.link.event_handlers["system.call_summary"] = lambda payload: asyncio.ensure_future(
        s.orchestrator.summarize_call(payload))
    s.link.event_handlers["system.listen_notes"] = lambda payload: asyncio.ensure_future(
        s.orchestrator.summarize_listening(payload))
    # "stop" said or typed on the computer (Ask box, voice): stop every answer and task here too
    s.link.event_handlers["system.stop"] = lambda payload: asyncio.ensure_future(stop_all_turns(s, tell_pc=False))

    def on_activity(payload):
        """The companion brain's minute-by-minute note: which app/window and for how long (learned over time)."""
        import datetime as _dt

        at = float(payload.get("at") or time.time())
        t = _dt.datetime.fromtimestamp(at)
        for it in (payload.get("items") or [])[:8]:
            s.db.execute("INSERT INTO activity(day, hour, app, title, seconds, created_at) VALUES (?, ?, ?, ?, ?, ?)",
                         (t.strftime("%Y-%m-%d"), t.hour, str(it.get("app", ""))[:80], str(it.get("title", ""))[:160],
                          float(it.get("seconds") or 0), at))
        if t.minute == 0:  # keep 60 days
            s.db.execute("DELETE FROM activity WHERE created_at < ?", (at - 60 * 86400,))

    def on_inventory(payload):
        s.db.set_setting("installed_apps", [str(a)[:60] for a in (payload.get("apps") or [])][:400])
        if isinstance(payload.get("mac"), dict) and payload["mac"]:
            s.db.set_setting("this_mac", payload["mac"])

    s.link.event_handlers["system.activity"] = on_activity
    s.link.event_handlers["system.inventory"] = on_inventory
    s.pairing.on_paired = s.link.reconnect_now
    s.audit.listeners.append(lambda e: asyncio.get_event_loop().create_task(s._broadcast({"type": "activity", "entry": e})))
    s.link.start()
    loops = [asyncio.create_task(watch_loop(s)), asyncio.create_task(consolidation_loop(s)),
             asyncio.create_task(bots_loop(s)), asyncio.create_task(team.loop(s)), asyncio.create_task(_relay_loop(s))]
    log.info("Roxxe Pi Hub started (encrypted memory: %s)", s.db.encrypted)
    yield
    for t in loops:
        t.cancel()
    await s.team_server.stop()
    await s.link.stop()
    s.db.close()


app = FastAPI(title="Roxxe", lifespan=lifespan, docs_url=None, redoc_url=None)
STATIC = APP_DIR / "static"


class _Files(StaticFiles):
    """Roxxe's own pages and scripts; on Windows they say "this PC" and "Alt" instead of "this Mac" and "Option"."""

    async def get_response(self, path, scope):
        if (winfix.WINDOWS or winfix.LINUX) and path.endswith((".js", ".html")):
            f = (STATIC / path).resolve()
            if f.is_relative_to(STATIC.resolve()) and f.is_file():
                kind = "text/javascript" if path.endswith(".js") else "text/html"
                return Response(winfix.page_to_windows(f.read_text(encoding="utf-8"), f.name), media_type=kind)
        return await super().get_response(path, scope)


app.mount("/static", _Files(directory=STATIC), name="static")


def _from_outside(headers) -> bool:
    """A website open in the browser trying to reach Roxxe (it can call this address too): its own address is in Origin,
    or it poses as this one with its own name in Host. Roxxe's window and the Mac app never look like that."""
    host = str(headers.get("host") or "").lower()
    name = host.rsplit(":", 1)[0] if not host.endswith("]") else host
    if os.environ.get("CLICK_STANDALONE") and name not in ("127.0.0.1", "localhost", "[::1]", "testserver"):
        return True
    origin = headers.get("origin")
    return bool(origin) and origin.lower().split("://")[-1] != host


@app.middleware("http")
async def auth_and_headers(request: Request, call_next):
    path = request.url.path
    if _from_outside(request.headers):
        return JSONResponse({"detail": "Only Roxxe's own window can do that."}, status_code=403)
    # Static files are just the app's code (no private data), so they load without login.
    if (UI_HASH and path not in OPEN_PATHS and not path.startswith("/static/")
            and not _valid_session(request.cookies.get("click_session"))):
        if path.startswith("/api/"):
            return JSONResponse({"detail": "Please log in."}, status_code=401)
        return Response(status_code=302, headers={"Location": "/login"})
    if path.startswith("/api/") and not (path in LOCKED_OK and (request.method == "GET" or path in SIGN_IN_PATHS)) and services is not None:
        from . import login as _login
        if _login.locked(services.db):  # signed out: nothing about the person or the company leaves the database
            return JSONResponse({"detail": "Sign in to Roxxe first."}, status_code=423)
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "no-referrer"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data: blob:; style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; connect-src 'self'; frame-ancestors 'none'")
    return response


def S() -> Services:
    if services is None:
        raise HTTPException(503, "Starting up")
    return services


# ---- pages -----------------------------------------------------------------------------------------------
@app.get("/", response_class=HTMLResponse)
async def index():
    return _fresh((STATIC / "index.html").read_text())


def _fresh(html: str) -> str:
    """Stamp each of our own files with when it last changed, so the window never shows an old saved copy
    after an update (the look and the buttons always match the current version)."""
    import re as _re

    def stamp(m):
        f = STATIC / m.group(2)
        try:
            return f'{m.group(1)}/static/{m.group(2)}?v={int(f.stat().st_mtime)}"'
        except OSError:
            return m.group(0)

    if winfix.WINDOWS or winfix.LINUX:
        html = winfix.page_to_windows(html)
    return _re.sub(r'((?:href|src)=")/static/([\w./-]+?\.(?:css|js))"', stamp, html)


@app.get("/login", response_class=HTMLResponse)
async def login_page():
    return _fresh((STATIC / "login.html").read_text())


@app.get("/favicon.svg")
async def favicon():
    return FileResponse(STATIC / "favicon.svg", media_type="image/svg+xml")


@app.get("/manifest.json")
async def manifest():
    return JSONResponse({"name": "Roxxe", "short_name": "Roxxe", "start_url": "/", "display": "standalone",
                         "background_color": "#111114", "theme_color": "#7c3aed",
                         "icons": [{"src": "/favicon.svg", "sizes": "any", "type": "image/svg+xml"}]})


class LoginBody(BaseModel):
    password: str


_login_failures: dict[str, list[float]] = {}


@app.post("/api/login")
async def login(body: LoginBody, request: Request):
    if not UI_HASH:
        return {"ok": True}
    ip = request.client.host if request.client else "?"
    recent = [t for t in _login_failures.get(ip, []) if time.time() - t < 300]
    if len(recent) >= 8:
        raise HTTPException(429, "Too many attempts. Wait 5 minutes.")
    if not check_password(body.password, UI_HASH):
        recent.append(time.time())
        _login_failures[ip] = recent
        await asyncio.sleep(1)
        raise HTTPException(401, "Wrong password.")
    token = secrets.token_urlsafe(32)
    sessions = {k: v for k, v in S().db.get_setting("ui_sessions", {}).items() if v > time.time()}
    sessions[hashlib.sha256(token.encode()).hexdigest()] = time.time() + 30 * 86400
    S().db.set_setting("ui_sessions", sessions)
    S().audit.log("permission", "login", f"from {ip}")
    resp = JSONResponse({"ok": True})
    resp.set_cookie("click_session", token, max_age=30 * 86400, httponly=True, samesite="strict")
    return resp


@app.post("/api/logout")
async def logout(request: Request):
    token = request.cookies.get("click_session")
    if token:
        sessions = S().db.get_setting("ui_sessions", {})
        sessions.pop(hashlib.sha256(token.encode()).hexdigest(), None)
        S().db.set_setting("ui_sessions", sessions)
    resp = JSONResponse({"ok": True})
    resp.delete_cookie("click_session")
    return resp


# ---- status / settings -----------------------------------------------------------------------------------
@app.get("/api/status")
async def status():
    return S().status()


@app.post("/api/mac-permissions")
async def mac_permissions(body: dict | None = None):
    """Settings > Mac permissions: ask the Roxxe app on the Mac which permissions are really on (or open one's page,
    or restart Roxxe)."""
    body = body or {}
    payload = {k: body[k] for k in ("open", "restart") if body.get(k)}
    try:
        return await S().link.request("system", "mac_permissions", payload, timeout=15)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(503, f"Couldn't reach the Roxxe app on your Mac ({exc})")


@app.get("/api/settings")
async def get_settings():
    return S().settings()


@app.put("/api/settings")
async def put_settings(body: dict):
    s = S()
    current = s.db.get_setting("ui_settings", {})
    for k, v in body.items():
        if k not in DEFAULT_SETTINGS:
            continue
        if k in SETTING_CHOICES and v not in SETTING_CHOICES[k]:
            raise HTTPException(400, f"{k} can't be {v!r}")
        if isinstance(DEFAULT_SETTINGS[k], bool):
            v = bool(v)
        elif k == "menu_hidden":
            v = [x for x in v if isinstance(x, str) and re.fullmatch(r"[a-z][a-z-]{1,29}", x)][:40] if isinstance(v, list) else []
        elif k == "dictation_custom":
            v = dictation.clean_key(v)
            if v is None:
                raise HTTPException(400, "Pick a key with Control, Option or Command, a function key, or a single "
                                         "Option/Command/Control key")
        elif k in ("accent_color", "cursor_color") and not re.fullmatch(r"#[0-9a-fA-F]{6}", str(v)):
            raise HTTPException(400, "Pick a colour like #4c8dff")
        current[k] = v
    s.db.set_setting("ui_settings", current)
    if "assistant_name" in body:
        s.db.set_setting("assistant_name", str(body["assistant_name"])[:40] or "Roxxe")
    await s.push_settings_to_pc()
    await s._broadcast(s.status())
    return s.settings()


@app.get("/api/business")
async def get_business():
    """Roxxe for Business: business mode and the personal features it hides (Settings > Extra features)."""
    s = S()
    on = business.extras(s.db)
    return {"business_mode": business.is_on(s.db), "can_switch": business.may_switch_off(s.db) or not business.is_on(s.db),
            "extras": [{"key": k, "name": v[0], "desc": v[1], "on": on[k]} for k, v in business.HIDDEN.items()],
            "hidden_patterns": business.patterns(s.db)}  # the page skips suggestions for switched-off features


@app.put("/api/business")
async def put_business(body: dict):
    s = S()
    if "business_mode" in body:
        if not body["business_mode"] and not business.may_switch_off(s.db):
            raise HTTPException(403, business.MANAGER_SWITCH)
        s.db.set_setting("business_mode", bool(body["business_mode"]))
    for k, v in (body.get("extras") or {}).items():
        if k in business.HIDDEN:
            business.set_extra(s.db, k, bool(v))
    await s.push_settings_to_pc()
    return await get_business()


@app.get("/api/company")
async def get_company():
    """Roxxe for Business: this Roxxe's company (owner or employee) and this person's AI License progress."""
    from . import login as _login
    s = S()
    if _login.locked(s.db):  # only what the sign-in screen needs
        return {**_login.view(s.db), "role": team.info(s.db).get("role"), "needs_seat": team.needs_seat(s.db), "roles": []}
    p = team.progress(s.db)
    key, words = team.status_of(p)
    out = {**team.public(s.db), "progress": p, "status": key, "status_words": words,
           "has_license_file": team.license_file(s.db) is not None, "needs_seat": team.needs_seat(s.db), **_login.view(s.db)}
    if out.get("role") == "owner":
        out["journey"] = team.journey(s.db)  # the owner's checklist: team and licenses, AI-Certified Business
    return out


@app.post("/api/dictate")
async def dictate(body: dict):
    """Dictation: the Mac app sends what you said; this sends back clean text to type (dictation.py)."""
    from . import dictation
    s = S()
    st = s.settings() if callable(getattr(s, "settings", None)) else {}
    style = str(body.get("style") or st.get("dictation_style") or "clean")
    r = await dictation.clean(s.orchestrator, str(body.get("text") or "")[:20000], dictation.known_words(s.db), style)
    try:
        from . import workkit
        workkit.count(s.db, "dictation")
    except Exception:  # noqa: BLE001
        pass
    return r


@app.get("/api/dictate/words")
async def dictate_words():
    from . import dictation
    s = S()
    return {"words": dictation.known_words(s.db), "own": s.db.get_setting("dictation_words", None) or []}


@app.put("/api/dictate/words")
async def put_dictate_words(body: dict):
    words = [str(w).strip()[:40] for w in (body.get("words") or []) if str(w).strip()][:200]
    S().db.set_setting("dictation_words", words)
    return await dictate_words()


@app.get("/api/first-steps")
async def get_first_steps():
    """The getting-started card on the chat's start screen (managers: set up; employees: day one)."""
    return team.first_steps(S().db)


@app.post("/api/first-steps")
async def post_first_steps(body: dict):
    return team.mark_step(S().db, str(body.get("key") or ""))


@app.post("/api/hub")
async def hub_call(body: dict):
    """The Team Hub: chat, announcements, polls, shout-outs, tasks, shared prompts, handbook (hub.py)."""
    from . import hub
    code, out = await hub.local(S().db, body if isinstance(body, dict) else {})
    if code != 200:
        raise HTTPException(code, out.get("detail", "That didn't work."))
    return out


@app.post("/api/hub/phone")
async def hub_phone(body: dict):
    """The owner pairs a phone: a 6-digit code and the address to open on the phone (office Wi-Fi only)."""
    from . import hub
    s = S()
    if team.info(s.db).get("role") != "owner":
        raise HTTPException(403, "Only the owner's Roxxe can pair a phone.")
    if body.get("forget"):
        hub.phone_forget(s.db)
        return {"ok": True}
    await s.team_server.ensure()
    return hub.phone_pin(s.db)


@app.post("/api/company/certificate")
async def company_certificate():
    """The AI-Certified Business certificate, saved to Documents/Roxxe and opened (once everything is done)."""
    s = S()
    if team.info(s.db).get("role") != "owner" or not team.journey(s.db)["certified"]:
        raise HTTPException(400, "Finish every step on the checklist first.")
    name = re.sub(r"[^\w .-]+", "", team.info(s.db).get("company_name", ""))[:40].strip() or "Company"
    try:
        res = await s.link.request("skills", "run", {"plan": [{"skill": "make_file", "name": f"AI-Certified Business - {name}.html",
                                                               "text": team.company_certificate_html(s.db), "open": True}],
                                                     "summary": "Make your company certificate", "preapproved": True}, timeout=30)
        ok = bool(res.get("steps"))
    except Exception:  # noqa: BLE001
        ok = False
    if not ok:
        raise HTTPException(503, "Couldn't reach the Roxxe app on your Mac to save the certificate.")
    return {"ok": True, "message": "Saved to Documents/Roxxe and opened."}


@app.post("/api/company/setup")
async def company_setup(body: dict):
    s = S()
    if team.info(s.db).get("role") or team.needs_seat(s.db):  # a seat code decides who is a manager (company_activate)
        raise HTTPException(403, "Type your seat code to set up Roxxe.")
    try:
        if body.get("role") == "owner":
            team.setup_owner(s.db, body.get("company_name", ""), body.get("your_name", ""))
        elif body.get("role") == "employee":
            team.setup_employee(s.db, body.get("join_code", ""), body.get("your_name", ""), body.get("job_role", ""))
        else:
            raise ValueError("Pick owner or employee.")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    msg = ""
    if body.get("role") == "employee":
        ok, msg = await team.join(s.db, body.get("address"))
    await s.team_server.ensure()
    return {**(await get_company()), "message": msg}


@app.get("/api/company/offered")
async def company_offered():
    """A seat code from the website's "Set up my Roxxe" button, or just copied: the code screen fills it in. The person
    still presses Sign In. Never offered once a seat is in."""
    return team.offered() if team.needs_seat(S().db) else {"code": "", "how": ""}


@app.post("/api/company/check")
async def company_check(body: dict):
    """Step 1 of setup: check a seat code (on this Mac). Says whether it's a manager or employee seat, and whether this
    Roxxe was set up before (then it keeps everything and only needs the code)."""
    s = S()
    try:
        seat = await team.check_seat(s.db, str(body.get("code", "")))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {"seat": seat["seat"], "member": seat["member"], "name": seat["name"], "company": seat["company"], "known_name": seat["known_name"],
            "code": team.pretty_seat(str(body.get("code", ""))), "roles": team.ROLES}


@app.post("/api/company/activate")
async def company_activate(body: dict):
    """Step 2: save the seat. A Roxxe set up before keeps everything; a new manager seat sets up the company; a new
    employee seat joins the manager's Roxxe (found on the office Wi-Fi)."""
    s = S()
    code = str(body.get("code", ""))
    was_joined = bool(team.info(s.db).get("joined"))
    try:
        seat = await team.check_seat(s.db, code)
        team.activate_seat(s.db, code, seat, str(body.get("your_name", "")), str(body.get("job_role", "")),
                           str(body.get("company_name", "")))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    msg = ""
    if seat["member"] and not was_joined:
        ok, msg = await team.join(s.db, body.get("address"))
    await s.team_server.ensure()
    return {**(await get_company()), "message": msg}


@app.post("/api/company/early")
async def company_early(body: dict):
    """A new manager starts: early access code, company and name. Their manager seat is made and saved in one go."""
    s = S()
    try:
        await team.start_early(s.db, str(body.get("early_code") or ""), str(body.get("company_name") or ""), str(body.get("your_name") or ""))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    await s.team_server.ensure()
    return {**(await get_company()), "message": ""}


@app.get("/api/nearby")
async def nearby_state():
    """A new person who pressed Ask to join: is there an answer yet?"""
    from . import nearby
    return nearby.state()


@app.post("/api/nearby")
async def nearby_do(body: dict):
    """A new person: look for companies on this Wi-Fi, ask one of them to let you join, or stop asking."""
    from . import nearby
    s = S()
    a = body.get("action")
    if a == "cancel":
        return await nearby.cancel()
    if not team.needs_seat(s.db) or team.info(s.db).get("role"):
        raise HTTPException(403, "This Roxxe is set up already.")
    if a == "look":
        try:
            return {"companies": await nearby.look(), "roles": team.ROLES}
        except Exception:  # noqa: BLE001
            log.warning("looking for companies nearby", exc_info=True)
            raise HTTPException(503, "I couldn't look on this Wi-Fi. Check that you're connected, then try again.")
    try:
        return await nearby.ask(s.db, str(body.get("where") or ""), str(body.get("name") or ""), str(body.get("job_role") or ""),
                                after=s.team_server.ensure)
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.get("/api/invites")
async def get_invites():
    from . import nearby
    s = S()
    from . import startover
    boss = team.info(s.db).get("role") == "owner"
    return {"asking": nearby.asking() if boss else [], "left": startover.left(s.db) if boss else [], "can_invite": team.can_invite(s.db), "invites": team.invites(s.db) if team.can_invite(s.db) else [],
            "owner": team.info(s.db).get("role") == "owner"}


@app.post("/api/invites")
async def post_invites(body: dict):
    """Invite someone to the team, cancel an invite, or write the invite email (a draft: nothing is sent)."""
    s = S()
    if not team.can_invite(s.db):
        raise HTTPException(403, "Only managers can invite people.")
    a, code = str(body.get("action") or "invite"), str(body.get("code") or "")
    try:
        if a == "invite":
            out = await team.invite(s.db, str(body.get("seat") or ""), str(body.get("name") or ""), str(body.get("early_code") or ""))
        elif a in ("left_keep", "left_close"):
            from . import startover
            _owner_only(s.db, "decide about a seat")
            out = await startover.answer(s.db, str(body.get("id") or ""), a == "left_close")
        elif a in ("accept", "decline"):
            from . import nearby
            _owner_only(s.db, "answer someone who's asking to join")
            out = await nearby.answer(s.db, str(body.get("ask") or ""), a == "accept", str(body.get("seat") or ""), str(body.get("early_code") or ""))
        elif a == "cancel":
            out = {"message": await team.cancel_invite(s.db, code)}
        elif a == "email":
            x = next((x for x in team.invites(s.db) if x["code"] == code), None)
            if not x:
                raise ValueError("That invite isn't on your list.")
            try:
                res = await s.link.request("skills", "run", {"plan": [team.invite_email(s.db, x)], "summary": "Write the invite email",
                                                             "preapproved": True}, timeout=45)
                ok = bool(res.get("steps"))
            except Exception:  # noqa: BLE001
                ok = False
            if not ok:
                raise ValueError("I couldn't open an email here. Copy the invite and paste it into your email instead.")
            out = {"message": "The email is ready to check. Add their address, then send it yourself."}
        else:
            raise ValueError("Unknown action.")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return {**(await get_invites()), **out}


async def _rule_watch(s, send, question: str, answer: str) -> None:
    """After an answer: a reminder when the request or the answer would break a company rule."""
    from . import rulebook

    orch = s.orchestrator
    try:
        # the plain number rules at once ("20% off"), the AI's look only when no question is waiting
        found = rulebook.quick_check(s.db, question, answer)
        if not found:
            found = await orch.polite(lambda: rulebook.watch(orch, question, answer))
        if found:
            await send({"type": "notice", "icon": "shield", "text": rulebook.reminder_text(found)})
    except Exception:  # noqa: BLE001
        log.info("rule watch", exc_info=True)


# ---------------------------------------------------------------------------------- rules, training and workflows
def _owner_only(db, what: str) -> None:
    if team.info(db).get("role") != "owner":
        raise HTTPException(403, f"Only a manager can {what}.")


@app.get("/api/rulebook")
async def get_rulebook():
    from . import rulebook
    s = S()
    if team.info(s.db).get("role") == "employee":
        try:
            from . import hub
            await hub.local(s.db, {"action": "view"})  # a fresh copy from the manager's Roxxe when it can
        except Exception:  # noqa: BLE001
            pass
    return rulebook.view(s.db)


@app.post("/api/rulebook")
async def rulebook_action(body: dict):
    from . import rulebook
    s = S()
    a = body.get("action")
    if a == "add":
        _owner_only(s.db, "change the company rules")
        rulebook.add_rules(s.db, str(body.get("text") or ""))
    elif a == "edit":
        _owner_only(s.db, "change the company rules")
        rulebook.edit_rule(s.db, int(body.get("id") or 0), str(body.get("text") or ""))
    elif a == "remove":
        _owner_only(s.db, "change the company rules")
        rulebook.remove_rule(s.db, int(body.get("id") or 0))
    elif a == "build":
        _owner_only(s.db, "build the training")
        if rulebook._building.get("on"):
            raise HTTPException(409, "Roxxe is already building the training. Give it a minute.")
        s.orchestrator._spawn(rulebook.build(s.orchestrator, str(body.get("text") or ""), str(body.get("title") or ""),
                                             bool(body.get("use_brain", True))))
        await asyncio.sleep(0.05)
    elif a == "edit_module":
        _owner_only(s.db, "change the training")
        pts = body.get("points")
        rulebook.edit_module(s.db, int(body.get("id") or 0), str(body.get("title") or "") or None,
                             [str(p) for p in pts] if isinstance(pts, list) else None)
    elif a == "remove_module":
        _owner_only(s.db, "change the training")
        rulebook.remove_module(s.db, int(body.get("id") or 0))
    elif a == "unshare":
        _owner_only(s.db, "change team workflows")
        rulebook.unshare_workflow(s.db, int(body.get("id") or 0))
    elif a == "share":
        _owner_only(s.db, "share workflows")
        if not s.link.connected:
            raise HTTPException(409, "Roxxe's Mac app isn't connected.")
        found = (await s.link.request("skills", "library", {"op": "get", "query": str(body.get("name") or "")},
                                      timeout=20)).get("skill")
        if not found or not found.get("steps"):
            raise HTTPException(404, "I couldn't find that recording.")
        rulebook.share_workflow(s.db, found, team.info(s.db).get("your_name") or "")
    elif a == "my_skills":
        if not s.link.connected:
            return {"skills": []}
        return await s.link.request("skills", "library", {"op": "list"}, timeout=20)
    else:
        raise HTTPException(400, "Unknown action.")
    return rulebook.view(s.db)


@app.post("/api/rulebook/file")
async def rulebook_file(file: UploadFile = File(...)):
    """Training material from a document (PDF, Word, Excel, text): its text comes back to go in the box."""
    s = S()
    _owner_only(s.db, "add training material")
    data = await file.read(25 * 1024 * 1024 + 1)
    if len(data) > 25 * 1024 * 1024:
        raise HTTPException(413, "That file is over 25 MB.")
    text = await asyncio.to_thread(extract_text, file.filename or "document", data)
    if not text or text.startswith("(Could not read") or len(text.strip()) < 20:
        raise HTTPException(400, "Roxxe can read PDF, Word, Excel, CSV and text files. A scanned PDF has no text to read.")
    return {"name": file.filename, "text": text[:20000]}


# --------------------------------------------------------------------------------------------- feedback and account
@app.get("/api/feedback")
async def get_feedback():
    from . import feedback
    return feedback.view(S().db)


@app.post("/api/feedback")
async def post_feedback(body: dict):
    from . import feedback, hub
    s = S()
    kind = body.get("kind")
    if kind == "rate":
        return feedback.rate(s.db, bool(body.get("up")), str(body.get("reason") or ""), str(body.get("note") or ""),
                             body.get("conversation_id"))
    text = str(body.get("text") or "").strip()
    if len(text) < 3:
        raise HTTPException(400, "Write a few words first.")
    item = feedback.note(s.db, str(kind or "idea"), text, bool(body.get("to_manager")))
    sent = False
    if item["to_manager"] and team.info(s.db).get("role") == "employee":
        label = "Problem report" if item["kind"] == "problem" else "Idea"
        code, _ = await hub.local(s.db, {"action": "post", "to": "owner", "text": f"{label} for Roxxe: {text[:1500]}"})
        sent = code == 200
    try:
        await team.report(s.db, force=True)
    except Exception:  # noqa: BLE001
        pass
    return {"ok": True, "sent_to_manager": sent}


@app.post("/api/report")
async def make_report(body: dict):
    """Report a problem: a file on the Desktop (no chats, no typing), shown in Finder."""
    from . import feedback
    s = S()
    perms, version, build = {}, "", ""
    try:
        if s.link.connected:
            info = await s.link.request("app", "about", {}, timeout=15)
            version, build, perms = info.get("version", ""), info.get("build", ""), info.get("permissions") or {}
    except Exception:  # noqa: BLE001
        pass
    text = feedback.report_text(s.db, version, build, perms, str(body.get("what") or ""))
    path = await asyncio.to_thread(feedback.save_report, text)
    await asyncio.to_thread(winfix.reveal, str(path))
    return {"path": str(path), "name": path.name}


@app.post("/api/contact")
async def contact(body: dict):
    """A message to the Roxxe team, saved as a file on the Desktop (Roxxe never sends anything on its own)."""
    from . import feedback
    s = S()
    if body.get("reveal"):
        p = Path(str(body["reveal"]))
        if p.name.startswith("Roxxe message") and p.exists():
            await asyncio.to_thread(winfix.reveal, p)
        return {"ok": True}
    msg = str(body.get("text") or "").strip()[:8000]
    if not msg:
        raise HTTPException(400, "Write a message first.")
    acct = feedback.account(s.db)
    head = f"About: {str(body.get('about') or 'A question')[:40]}\nFrom: {acct.get('name') or 'Roxxe user'}" + \
           (f" ({acct['company']}, {acct.get('seat') or 'seat'})" if acct.get("company") else "") + "\n\n" + msg + "\n"
    if body.get("report"):
        perms, version, build = {}, "", ""
        try:
            if s.link.connected:
                info = await s.link.request("app", "about", {}, timeout=15)
                version, build, perms = info.get("version", ""), info.get("build", ""), info.get("permissions") or {}
        except Exception:  # noqa: BLE001
            pass
        head += "\n\n---- problem report ----\n" + feedback.report_text(s.db, version, build, perms, "")
    feedback.note(s.db, "contact", msg[:500])
    path = await asyncio.to_thread(feedback.save_report, head, "Roxxe message")
    return {"path": str(path), "note": f"Saved on your Desktop as \u201c{path.name}\u201d. Attach it to an email to the Roxxe team."}


@app.get("/api/account")
async def get_account():
    from . import feedback, login as _login
    return {**feedback.account(S().db), "login": _login.view(S().db)}


@app.put("/api/account")
async def put_account(body: dict):
    from . import feedback
    try:
        return feedback.update_account(S().db, body.get("name"), body.get("email"), body.get("job_role"))
    except ValueError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/account/signout")
async def account_signout():
    from . import feedback
    from . import login as _login
    s = S()
    if _login.exists(s.db):
        await stop_all_turns(s)
        _login.sign_out(s.db)  # the seat stays; the email and password open it again
    else:
        feedback.sign_out(s.db)
    return {"ok": True, "needs_seat": team.needs_seat(s.db), "locked": _login.locked(s.db)}


@app.post("/api/account/startover")
async def account_startover(body: dict):
    """An employee makes Roxxe forget everything on this computer. It closes, deletes it all and opens like new."""
    from . import startover
    s = S()
    try:
        await asyncio.to_thread(startover.check, s.db, body.get("password") or "", body.get("words") or "")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    if not s.link.connected:
        raise HTTPException(503, "Roxxe is still starting. Try again in a few seconds.")
    await stop_all_turns(s)
    told = await startover.begin(s.db, s.cfg.data_dir.parent)
    await s.link.send_event("system", "start_over", {})
    return {"ok": True, "told": told}


@app.post("/api/signin")
async def signin(body: dict):
    """Create the sign-in, sign in, change the password (login.py). Passwords are never logged or stored, only a hash."""
    from . import login as _login
    db, act = S().db, str(body.get("action") or "")
    if _login.locked(db) and act not in ("signin", "unlock"):
        raise HTTPException(423, "Sign in to Roxxe first.")
    try:
        if act == "unlock":
            await asyncio.to_thread(_login.unlock, db, body.get("password"))
        elif act == "signin":
            await asyncio.to_thread(_login.sign_in, db, body.get("email"), body.get("password"))
        elif act == "create":
            await asyncio.to_thread(_login.create, db, body.get("email"), body.get("password"))
        elif act == "change":
            await asyncio.to_thread(_login.change, db, body.get("old"), body.get("password"))
        elif act == "later":
            _login.later(db)
        elif act == "ask":
            _login.ask_every_time(db, bool(body.get("on")))
        elif act == "touch":
            await asyncio.to_thread(_login.set_touch, db, bool(body.get("on")))
        else:
            raise ValueError("Unknown request.")
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return _login.view(db)


@app.post("/api/signin/reset")
async def signin_reset(body: dict):
    from . import login as _login
    try:
        await asyncio.to_thread(_login.reset, S().db, body.get("code"), body.get("password"))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return _login.view(S().db)


# ------------------------------------------------------------------------------------------------ the app itself
@app.get("/api/app")
async def get_app_info():
    """Version, build, Mac permissions and software update state, from Roxxe's Mac app."""
    s = S()
    base = await asyncio.to_thread(_local_app_info)  # known even before the Mac side is ready
    if not s.link.connected:
        return {"connected": False, **base}
    try:
        got = await s.link.request("app", "about", {}, timeout=15)
        return {"connected": True, **base, **{k: v for k, v in got.items() if v not in (None, "")}}
    except Exception as exc:  # noqa: BLE001
        return {"connected": False, **base, "error": str(exc)[:200]}


def _local_app_info() -> dict:
    """Version, build and macOS as this process sees them (the hub runs inside the Roxxe app)."""
    info: dict = {}
    try:
        import platform as _pf

        info["macos"] = _pf.mac_ver()[0] or (f"{_pf.release()} ({_pf.version()})" if winfix.WINDOWS else _pf.freedesktop_os_release().get("PRETTY_NAME", "Linux") if winfix.LINUX else "")
    except Exception:  # noqa: BLE001
        pass
    try:
        from companion import __version__ as v  # noqa: PLC0415 - only inside the Mac app
        from companion.updater import this_build  # noqa: PLC0415

        b = this_build()
        info.update({"version": v, "build": str(b.get("build") or "local"), "built": b.get("built") or 0})
    except Exception:  # noqa: BLE001
        pass
    return info


@app.post("/api/app/update")
async def app_update(body: dict):
    """Software Update: "check" now, or "install" the update that's ready (Roxxe restarts)."""
    s = S()
    if not s.link.connected:
        raise HTTPException(409, "Roxxe's Mac app isn't connected.")
    op = "install" if body.get("op") == "install" else "auto" if body.get("op") == "auto" else "check"
    return await s.link.request("app", "update", {"op": op, "on": bool(body.get("on", True))}, timeout=60)


@app.get("/api/value")
async def get_value():
    """The manager's value report: what Roxxe did for the team (counts only, never anyone's words)."""
    from . import feedback, rulebook, workkit
    s = S()
    _owner_only(s.db, "see the value report")
    tv = team.team_view(s.db)
    people = tv.get("people") or []
    totals = workkit.totals(s.db, people)
    weeks = [0] * 8
    rows = []
    for p in people:
        st = p.get("stats") or {}
        for i, v in enumerate((st.get("weeks") or [])[-8:]):
            weeks[8 - len((st.get("weeks") or [])[-8:]) + i] += v
        pr = p.get("progress") or {}
        tr, fb = pr.get("training") or {}, pr.get("feedback") or {}
        if p.get("you"):
            tr, fb = rulebook.progress_summary(s.db), feedback.counts(s.db)
        rows.append({"name": p.get("name"), "you": bool(p.get("you")), "job": p.get("job_role") or "",
                     "tasks": sum((st.get("week") or {}).values()), "month_tasks": st.get("month_tasks") or 0,
                     "minutes": st.get("month_minutes") or 0, "licensed": bool(pr.get("license")),
                     "training": tr, "up": fb.get("up", 0), "down": fb.get("down", 0),
                     "reminders": pr.get("reminders", 0) if not p.get("you") else int(s.db.get_setting(rulebook.REMINDED, 0) or 0)})
    ups, downs = sum(r["up"] for r in rows), sum(r["down"] for r in rows)
    t = rulebook.training(s.db)
    trained = [r for r in rows if not r["you"] and r["training"].get("total")]
    return {"company": tv.get("company_name"), "totals": totals, "weeks": weeks, "people": rows,
            "helpful": round(100 * ups / (ups + downs)) if ups + downs else None, "ratings": ups + downs,
            "reminders": sum(r["reminders"] for r in rows), "modules": len(t.get("modules") or []),
            "trained_done": sum(1 for r in trained if r["training"].get("done") == r["training"].get("total")),
            "trained_of": len(trained), "rules": len(rulebook.rules(s.db)),
            "workflows": len(rulebook.workflows(s.db)), "brain": _brain_count(s.db)}


def _brain_count(db) -> int:
    try:
        from . import companybrain
        return sum(1 for f in companybrain.facts(db) if f.get("status") != "removed" and not f.get("hold"))
    except Exception:  # noqa: BLE001
        return 0


@app.post("/api/company/join")
async def company_join(body: dict):
    s = S()
    ok, msg = await team.join(s.db, body.get("address"))
    return {**(await get_company()), "ok": ok, "message": msg}


@app.post("/api/company/leave")
async def company_leave():
    s = S()
    team.leave(s.db)
    await s.team_server.ensure()
    return await get_company()


@app.get("/api/company/license-file")
async def company_license_file():
    s = S()
    f = team.license_file(s.db)
    if not f:
        raise HTTPException(404, "No license yet.")
    name = re.sub(r"[^\w-]+", "-", f["payload"]["name"]).strip("-") or "license"
    return Response(json.dumps(f, indent=1), media_type="application/json",
                    headers={"Content-Disposition": f'attachment; filename="AI-License-{name}.roxxelicense"'})


@app.get("/api/team")
async def get_team():
    s = S()
    if team.info(s.db).get("role") != "owner":
        raise HTTPException(403, "Only the owner's Roxxe has a Control Center.")
    return team.team_view(s.db)


@app.post("/api/team/savings")
async def team_savings(body: dict):
    """The owner sets the numbers behind 'money saved': average hourly pay, and what a cloud AI plan costs per person."""
    from . import workkit
    s = S()
    if team.info(s.db).get("role") != "owner":
        raise HTTPException(403, "Only the owner's Roxxe has a Control Center.")
    workkit.set_savings(s.db, body.get("wage"), body.get("cloud"))
    return team.team_view(s.db)


@app.get("/api/brain")
async def get_brain():
    """The Company Brain screen: what Roxxe knows about this company, and (for the owner) what needs them."""
    from . import companybrain
    s = S()
    if team.info(s.db).get("role") == "employee" and not s.db.get_setting(companybrain.CACHE, None):
        await companybrain.sync(s.db)
    return companybrain.view(s.db)


@app.post("/api/brain")
async def brain_action(body: dict):
    from . import companybrain
    s = S()
    db, a = s.db, body.get("action")
    role = team.info(db).get("role")
    if not role:
        raise HTTPException(409, "Set up your company first.")
    orch = s.orchestrator
    if a == "add":
        text = str(body.get("text") or "").strip()
        if len(text) < 3:
            raise HTTPException(400, "Write the fact first.")
        if companybrain._secret(text):
            raise HTTPException(400, "Passwords, card numbers and ID numbers never go in the Company Brain.")
        n = await companybrain.teach(orch, [{"sec": str(body.get("sec") or companybrain.guess_section(text)), "text": text}],
                                     src="owner" if role == "owner" else "employee", by=team.info(db).get("your_name", ""))
        if not n:
            raise HTTPException(503, "Couldn't reach your company's Roxxe. Are you on the office Wi-Fi?")
        return companybrain.view(db)
    if role != "owner":
        raise HTTPException(403, "Only the owner can change that.")
    fid = int(body.get("id") or 0)
    if a == "remove":
        companybrain.remove_fact(db, fid)
    elif a == "confirm":
        companybrain.confirm_fact(db, fid)
    elif a == "keep":
        companybrain.resolve(db, fid)
    elif a == "edit":
        companybrain.edit_fact(db, fid, str(body.get("text") or ""))
    elif a == "answer_gap":
        if not companybrain.answer_gap(db, fid, str(body.get("text") or "")):
            raise HTTPException(400, "Write the answer first.")
    elif a == "dismiss_gap":
        st = companybrain._store(db)
        for g in st["gaps"]:
            if g["id"] == fid:
                g["done"] = True
        companybrain._save(db, st)
    elif a == "research":
        url = str(body.get("url") or "").strip()
        if not url and not companybrain._store(db)["research"].get("url"):
            raise HTTPException(400, "Type your website address.")
        orch._spawn(companybrain.research(orch, url))
    elif a == "reset":
        if companybrain.busy(db):
            raise HTTPException(409, "Roxxe is reading right now. Try again in a minute.")
        companybrain.reset(db)
    elif a == "ideas":
        if not await companybrain.ideas(orch):
            raise HTTPException(503, "Roxxe needs a few facts first, or the AI is busy. Try again in a minute.")
    else:
        raise HTTPException(400, "Unknown action.")
    return companybrain.view(db)


@app.post("/api/brain/files")
async def brain_files(files: list[UploadFile] = File(...), share: bool = False):
    """Documents for the Company Brain (only you see their facts unless you share them with the team)."""
    from . import companybrain, companystudy
    s = S()
    if team.info(s.db).get("role") != "owner":
        raise HTTPException(403, "Only the owner can add company documents.")
    out = []
    for f in files[:20]:
        data = await f.read(25 * 1024 * 1024 + 1)
        out.append({"name": f.filename, "ok": False, "why": "It's over 25 MB."} if len(data) > 25 * 1024 * 1024 else
                   await asyncio.to_thread(companystudy.add_document, s.db, f.filename or "document", data, share))
    return {"files": out, "brain": companybrain.view(s.db)}


@app.get("/api/insights")
async def get_insights():
    """The owner's insights and weekly report (patterns and counts, never anyone's words)."""
    from . import teamcoach
    s = S()
    if team.info(s.db).get("role") != "owner":
        raise HTTPException(403, "Only the owner's Roxxe has insights.")
    return {"insights": teamcoach.insights(s.db), "report": teamcoach.weekly_report(s.db)}


@app.get("/api/coach")
async def get_coach():
    """This person's practice scenarios, practice scores and work record."""
    from . import teamcoach
    s = S()
    c = team.info(s.db)
    role = c.get("job_role") or ("Owner or manager" if c.get("role") == "owner" else "Other")
    return {"scenarios": teamcoach.scenarios_for(role), "practice": (s.db.get_setting(teamcoach.LOG, None) or [])[-10:],
            "record": teamcoach.record(s.db)}


# ---- built-in AI tools (aitools.py): drafts and files only; nothing is sent by itself
def _tool_err(exc: Exception):
    raise HTTPException(400, str(exc) or "That didn't work. Try again.")


@app.post("/api/tools/{name}")
async def ai_tool(name: str, body: dict):
    from . import aitools, connectors, workkit
    s = S()
    o, db = s.orchestrator, s.db
    try:
        if name == "reply":
            r = await aitools.customer_reply(o, db, str(body.get("message") or ""), str(body.get("tone") or "friendly"))
        elif name == "review":
            r = await aitools.review_reply(o, db, str(body.get("review") or ""), int(body.get("stars") or 0))
        elif name == "quote":
            r = aitools.quote(db, str(body.get("customer") or "")[:80], list(body.get("items") or [])[:40],
                              str(body.get("notes") or ""), float(body.get("tax") or 0))
        elif name == "receipt":
            import base64
            import tempfile
            data = str(body.get("image") or "")
            data = data.split(",", 1)[1] if data.startswith("data:") else data
            raw = base64.b64decode(data or b"", validate=False)
            if len(raw) < 200:
                raise ValueError("Choose a photo or screenshot of the receipt.")
            if len(raw) > 25_000_000:
                raise ValueError("That picture is too big (25 MB at most).")
            suffix = "." + (str(body.get("ext") or "jpg").lower().strip(".")[:5] or "jpg")
            with tempfile.NamedTemporaryFile(suffix=suffix, delete=False) as f:
                f.write(raw)
            try:
                r = await asyncio.to_thread(aitools.read_receipt, Path(f.name))
            finally:
                Path(f.name).unlink(missing_ok=True)
        elif name == "receipt-save":
            r = {"path": aitools.save_receipt(body), **aitools.receipts_summary()}
        elif name == "receipts":
            return aitools.receipts_summary()
        elif name == "find":
            q = str(body.get("query") or "").strip()[:200]
            if len(q) < 2:
                raise ValueError("Say what you're looking for.")
            got = await s.link.request("mac", "search", {"queries": aitools.search_words(q), "kinds": aitools.kinds_for(q)})
            r = {"files": (got or {}).get("files", [])[:15]}
        elif name == "reveal":
            aitools.reveal(str(body.get("path") or ""))
            return {"ok": True}
        elif name == "open":
            aitools.open_path(str(body.get("path") or ""))
            return {"ok": True}
        elif name == "tasks":
            text = str(body.get("text") or "")[:6000]
            if len(text.split()) < 3:
                raise ValueError("Type or dictate your note first.")
            r = {"tasks": await aitools.tasks_ai(o, text)}
        elif name == "remind":
            r = {"added": await aitools.add_reminders(list(body.get("tasks") or []))}
        elif name == "meeting":
            r = await aitools.meeting_times(db, str(body.get("who") or "")[:60], str(body.get("topic") or "")[:120],
                                            int(body.get("minutes") or 30), int(body.get("days") or 5))
        elif name == "inbox":
            return await aitools.inbox(db, int(body.get("n") or 15))
        elif name == "email-reply":
            r = await aitools.email_reply(o, db, dict(body.get("mail") or {}))
        elif name == "gmail-draft":
            await aitools.save_gmail_draft(db, dict(body.get("mail") or {}), str(body.get("text") or "")[:8000])
            return {"ok": True}
        elif name == "google-reviews":
            from . import bizconnect
            return {"reviews": await bizconnect.google_reviews(db, int(body.get("n") or 10))}
        elif name == "review-post":
            from . import bizconnect
            text = str(body.get("text") or "").strip()
            if len(text) < 3:
                raise ValueError("Write the reply first.")
            await bizconnect.google_review_reply(str(body.get("id") or ""), text)
            s.audit.log("action", "google review reply posted", "the person pressed Post")
            return {"ok": True}
        else:
            raise HTTPException(404, "No such tool.")
    except HTTPException:
        raise
    except (ValueError, connectors.ConnectError) as exc:
        _tool_err(exc)
    except asyncio.TimeoutError:
        _tool_err(ValueError("Roxxe took too long. Try again in a moment."))
    try:
        cat = {"reply": "reply", "review": "reply", "email-reply": "email", "quote": "doc", "receipt-save": "numbers",
               "find": "question", "tasks": "plan", "meeting": "plan"}.get(name)
        if cat:
            workkit.count(db, cat)
    except Exception:  # noqa: BLE001
        pass
    return r


@app.get("/api/kit")
async def get_kit():
    """This person's toolkit: their job's tools, the ones Roxxe built for them, the team's, and what Roxxe learned."""
    from . import workkit
    s = S()
    c = team.info(s.db)
    role = c.get("job_role") or ("Owner or manager" if c.get("role") == "owner" else "Other")
    tools = workkit.all_tools(s.db, role)
    return {"role": role, "tools": [{k: t.get(k) for k in ("name", "what", "ask", "source", "uses", "learned")} for t in tools],
            "learned": workkit.learned(s.db), "stats": workkit.summary(s.db),
            "cat_names": {k: v[0] for k, v in workkit.CATS.items()}}


@app.post("/api/kit")
async def kit_action(body: dict):
    from . import workkit
    s = S()
    a = body.get("action")
    if a == "make":
        what = str(body.get("what") or "").strip()
        if len(what) < 6:
            raise HTTPException(400, "Say what the tool should do.")
        t = workkit.make_tool(s.db, what, str(body.get("name") or "").strip() or None)
        return {"ok": True, "name": t["name"]}
    if a == "delete":
        return {"ok": workkit.delete_tool(s.db, str(body.get("name") or ""))}
    if a == "forget":
        return {"ok": workkit.forget_rule(s.db, str(body.get("text") or ""))}
    if a == "learn":
        text = str(body.get("text") or "").strip()
        if len(text) < 4:
            raise HTTPException(400, "Write what Roxxe should always do.")
        workkit.add_rule(s.db, text[:1].upper() + text[1:200])
        return {"ok": True}
    raise HTTPException(400, "Unknown action.")


@app.delete("/api/team/{device_id}")
async def remove_from_team(device_id: str, keep: bool = False):
    """Someone left: off the team, and their seat deleted (or kept, with a new code for the next person)."""
    s = S()
    _owner_only(s.db, "remove someone")
    try:
        out = await team.close_seat(s.db, device_id, keep)
    except ValueError as exc:
        raise HTTPException(404, str(exc))
    return {**team.team_view(s.db), **out}


@app.post("/api/team/license-file")
async def add_license_file(body: dict):
    s = S()
    ok, msg = team.verify_file(s.db, body)
    if not ok:
        raise HTTPException(400, msg)
    return {**team.team_view(s.db), "message": msg}


@app.get("/api/system-prompt")
async def get_system_prompt():
    return {"text": S().cfg.system_prompt_path.read_text()}


@app.put("/api/system-prompt")
async def put_system_prompt(body: dict):
    text = str(body.get("text", ""))
    if not text.strip():
        raise HTTPException(400, "The system prompt can't be empty.")
    S().cfg.system_prompt_path.write_text(text)
    S().audit.log("permission", "system_prompt_edited", f"{len(text)} characters")
    return {"ok": True}


# ---- conversations ----------------------------------------------------------------------------------------
@app.get("/api/conversations")
async def list_conversations(q: str | None = None, limit: int = 300, offset: int = 0):
    """Chats, newest first. The side menu asks for a handful; the Chats page asks a page at a time, so thousands of
    chats never slow the window down."""
    db = S().db
    limit, offset = max(1, min(int(limit), 300)), max(0, int(offset))
    if q:
        like = f"%{q}%"
        return db.query(
            "SELECT DISTINCT c.* FROM conversations c LEFT JOIN messages m ON m.conversation_id = c.id "
            "WHERE c.title LIKE ? OR m.content LIKE ? ORDER BY c.updated_at DESC LIMIT ? OFFSET ?", (like, like, limit, offset))
    return db.query("SELECT * FROM conversations ORDER BY updated_at DESC LIMIT ? OFFSET ?", (limit, offset))


@app.get("/api/conversations/{cid}/messages")
async def conversation_messages(cid: int):
    rows = S().db.query("SELECT id, role, content, meta, created_at FROM messages WHERE conversation_id = ? "
                        "AND role IN ('user','assistant') ORDER BY id", (cid,))
    out = []
    for r in rows:
        meta = json.loads(r["meta"] or "{}")
        meta.pop("context", None)
        images = [S().images.get(i) for i in meta.get("images", [])]
        uploads = [S().db.one("SELECT id, filename, mime FROM uploads WHERE id = ?", (u,)) for u in meta.get("uploads", [])]
        out.append({**r, "meta": meta, "images": [i for i in images if i], "uploads": [u for u in uploads if u]})
    return out


@app.patch("/api/conversations/{cid}")
async def rename_conversation(cid: int, body: dict):
    title = str(body.get("title", "")).strip()[:100]
    if not title:
        raise HTTPException(400, "Title required")
    S().db.execute("UPDATE conversations SET title = ? WHERE id = ?", (title, cid))
    return {"ok": True}


@app.delete("/api/conversations/{cid}")
async def delete_conversation(cid: int):
    s = S()
    for m in s.db.query("SELECT id FROM messages WHERE conversation_id = ?", (cid,)):
        s.db.execute("DELETE FROM embeddings WHERE kind = 'message' AND ref_id = ?", (m["id"],))
    s.db.execute("DELETE FROM conversations WHERE id = ?", (cid,))
    s.audit.log("memory", "conversation_deleted", f"#{cid}")
    return {"ok": True}


# ---- uploads ------------------------------------------------------------------------------------------------
@app.post("/api/uploads")
async def upload(file: UploadFile = File(...)):
    s = S()
    data = await file.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise HTTPException(413, "File is larger than 25 MB.")
    filename = Path(file.filename or "file").name[:120]
    mime = file.content_type or mimetypes.guess_type(filename)[0] or "application/octet-stream"
    stored = f"{uuid.uuid4().hex}{Path(filename).suffix.lower()[:10]}"
    (s.cfg.uploads_dir / stored).write_bytes(data)
    text = None if is_image(filename) else extract_text(filename, data)
    if text is None and not is_image(filename):
        text = "(This file type can't be read as text.)"
    uid = s.db.execute("INSERT INTO uploads(filename, stored_name, mime, text_content, created_at) VALUES (?, ?, ?, ?, ?)",
                       (filename, stored, mime, text, time.time()))
    s.audit.log("file", "upload", filename)
    return {"id": uid, "filename": filename, "mime": mime, "is_image": is_image(filename)}


@app.get("/api/uploads/{uid}/file")
async def upload_file(uid: int):
    s = S()
    row = s.db.one("SELECT * FROM uploads WHERE id = ?", (uid,))
    if not row:
        raise HTTPException(404)
    return FileResponse(s.cfg.uploads_dir / row["stored_name"], media_type=row["mime"], filename=row["filename"])


# ---- images -------------------------------------------------------------------------------------------------
@app.get("/api/images")
async def list_images(conversation_id: int | None = None):
    return S().images.list(conversation_id)


@app.get("/api/pictures/{name}")
async def picture_file(name: str):
    """A picture shown in an answer (saved on this Mac when the answer was written)."""
    from .pictures import SAFE_NAME

    p = S().cfg.data_dir / "pictures" / name
    if not SAFE_NAME.match(name) or not p.exists():
        raise HTTPException(404)
    return FileResponse(p)


@app.get("/api/images/{image_id}/file")
async def image_file(image_id: int, download: bool = False):
    s = S()
    p = s.images.path(image_id)
    if not p or not p.exists():
        raise HTTPException(404)
    return FileResponse(p, media_type="image/png", filename=f"click-image-{image_id}.png" if download else None)


@app.delete("/api/images/{image_id}")
async def delete_image(image_id: int):
    if not S().images.delete(image_id):
        raise HTTPException(404)
    return {"ok": True}


@app.get("/api/image-jobs")
async def image_jobs():
    return S().images.queued()


# ---- memory ---------------------------------------------------------------------------------------------------
@app.get("/api/memory/facts")
async def facts(q: str | None = None):
    return S().memory.list_facts(q)


@app.post("/api/memory/facts")
async def add_fact(body: dict):
    res = await S().memory.add_fact(str(body.get("text", "")), body.get("category", "other"), 1.0, "manual",
                                    None, explicit=True)
    if res["status"] == "blocked":
        raise HTTPException(400, f"Not saved: {res['reason']}")
    return res


@app.patch("/api/memory/facts/{fid}")
async def edit_fact(fid: int, body: dict):
    try:
        res = await S().memory.edit_fact(fid, str(body.get("text", "")), body.get("category"))
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from exc
    if not res:
        raise HTTPException(404)
    return res


@app.delete("/api/memory/facts/{fid}")
async def delete_fact(fid: int):
    if not S().memory.delete_fact(fid):
        raise HTTPException(404)
    return {"ok": True}


@app.get("/api/memory/facts/{fid}/history")
async def fact_history(fid: int):
    return S().memory.fact_history(fid)


@app.get("/api/memory/episodes")
async def episodes():
    return S().db.query("SELECT * FROM episodes ORDER BY id DESC LIMIT 300")


@app.delete("/api/memory/episodes/{eid}")
async def delete_episode(eid: int):
    s = S()
    s.db.execute("DELETE FROM embeddings WHERE kind = 'episode' AND ref_id = ?", (eid,))
    s.db.execute("DELETE FROM episodes WHERE id = ?", (eid,))
    s.audit.log("memory", "episode_deleted", f"#{eid}")
    return {"ok": True}


@app.get("/api/memory/settings")
async def memory_settings():
    return {"categories": CATEGORIES, "blocked": sorted(S().memory.blocked_categories)}


@app.put("/api/memory/settings")
async def put_memory_settings(body: dict):
    S().memory.set_blocked_categories(list(body.get("blocked", [])))
    return {"categories": CATEGORIES, "blocked": sorted(S().memory.blocked_categories)}


@app.get("/api/memory/export")
async def export_memory():
    s = S()
    s.audit.log("memory", "exported", "")
    data = json.dumps(s.memory.export_all(), indent=2, default=str)
    return Response(data, media_type="application/json",
                    headers={"Content-Disposition": "attachment; filename=click-memory.json"})


@app.post("/api/memory/wipe")
async def wipe_memory(body: dict):
    if body.get("confirm") != "WIPE":
        raise HTTPException(400, "Type WIPE to confirm.")
    S().memory.wipe_all()
    return {"ok": True}


@app.post("/api/memory/consolidate")
async def consolidate():
    s = S()
    return await s.memory.consolidate(s.pc_backend if s.link.connected else s.pi_backend)


# ---- permissions / activity -------------------------------------------------------------------------------------
@app.get("/api/permissions")
async def get_permissions():
    s = S()
    return {"permissions": s.permissions.all(), "paused": s.permissions.paused}


@app.put("/api/permissions")
async def put_permissions(body: dict):
    s = S()
    for name, value in body.items():
        try:
            s.permissions.set(name, bool(value))
            s.audit.log("permission", f"{name}:{'on' if value else 'off'}", "changed in the Permissions panel")
        except KeyError:
            raise HTTPException(400, f"Unknown permission {name}") from None
    await s.push_settings_to_pc()
    await s._broadcast(s.status())
    return {"permissions": s.permissions.all(), "paused": s.permissions.paused}


@app.post("/api/pause")
async def pause(body: dict):
    s = S()
    paused = bool(body.get("paused", True))
    s.permissions.set_paused(paused)
    if paused:
        s.broker.deny_all()
    s.audit.log("permission", "pause" if paused else "resume", "from the chat")
    await s.link.send_event("system", "pause", {"paused": paused})
    await s.push_settings_to_pc()
    await s._broadcast(s.status())
    return {"paused": paused}


@app.get("/api/command-center")
async def command_center():
    """Roxxe Home: tasks, today, projects, saved things, clipboard: one place, nothing overwhelming."""
    import datetime as _dt
    from collections import Counter

    from . import assist

    db = S().db
    today = _dt.date.today().strftime("%Y-%m-%d")
    acts = db.query("SELECT app, seconds FROM activity WHERE day = ?", (today,))
    apps = Counter()
    for a in acts:
        apps[a["app"]] += a["seconds"] or 0
    week = time.time() - 7 * 86400
    notes = db.query("SELECT app, title, text, created_at FROM screen_history WHERE created_at > ? ORDER BY created_at DESC "
                     "LIMIT 400", (week,))
    files, sites, saved = Counter(), Counter(), []
    for n in notes:
        m = re.search(r"file \u201c([^\u201d]+)\u201d", n["text"] or "")
        if m:
            files[m.group(1)] += 1
        m = re.search(r"site ([\w.-]+)", n["text"] or "")
        if m:
            sites[m.group(1)] += 1
        if (n["title"] or "").startswith(("Saved:", "Call summary", "Notes:")) and len(saved) < 6:
            saved.append({"title": n["title"], "when": assist.when_text(n["created_at"])})
    return {
        "tasks": [{"id": t["id"], "text": t["text"], "due": t["due"]} for t in
                  db.query("SELECT id, text, due FROM tasks WHERE done = 0 ORDER BY id DESC LIMIT 12")],
        "today": [{"app": a, "minutes": round(sec / 60)} for a, sec in apps.most_common(6) if a],
        "projects": [f for f, _ in files.most_common(6)],
        "sites": [x for x, _ in sites.most_common(6)],
        "saved": saved,
        "clipboard": [{"text": c["text"][:120], "kind": c["kind"], "when": assist.when_text(c["created_at"])} for c in
                      db.query("SELECT text, kind, created_at FROM clipboard ORDER BY id DESC LIMIT 5")],
        "routines": db.get_setting("shortcuts", []) or [],
    }


# ready-made workflows (a local "marketplace": each says exactly what it does; one tap makes it your shortcut)
WORKFLOW_LIBRARY = [
    {"name": "start my day", "text": "open mail, calendar and safari then good morning",
     "what": "Opens Mail, Calendar and Safari, then gives your morning briefing."},
    {"name": "end my day", "text": "how did i spend my time today then help me write a short plan for tomorrow",
     "what": "Sums up your day and writes a short plan for tomorrow."},
    {"name": "focus mode", "text": "help me focus for 45 minutes then play some music for focusing",
     "what": "45-minute focus session (distracting apps hidden) with focus music."},
    {"name": "meeting prep", "text": "turn off night shift then turn the volume up then open zoom",
     "what": "Normal screen colors, sound up, Zoom open."},
    {"name": "clean my mac", "text": "tidy my downloads folder then tidy my desktop then find duplicate files in my downloads",
     "what": "Sorts Downloads and the desktop into folders and gathers duplicate copies (nothing deleted)."},
    {"name": "wind down", "text": "turn on night shift then dim the screen then play some relaxing music",
     "what": "Warmer colors, dimmer screen, calm music."},
    {"name": "study time", "text": "help me focus for 25 minutes then open notes",
     "what": "25-minute study session, with Notes open."},
    {"name": "weekly review", "text": "how did i spend my time this week then help me plan my week",
     "what": "Looks back at your week and plans the next one."},
    {"name": "check my mac", "text": "are my backups working then how much space do i have",
     "what": "Checks Time Machine and free space."},
    {"name": "movie night", "text": "dim the screen then turn on night shift then open netflix",
     "what": "Dims the screen, warm colors, opens Netflix."},
    {"name": "inbox zero", "text": "open mail then summarize the emails on my screen and tell me which need a reply",
     "what": "Opens Mail and tells you which emails need a reply."},
    {"name": "presentation mode", "text": "turn off night shift then max brightness then turn the volume up",
     "what": "Bright screen, true colors, sound up for presenting."},
]


# ---- connected plugins (Gmail, Calendar, Slack, Notion, Discord, Spotify, Reminders & Notes) ----------------------
@app.get("/api/connectors")
async def list_connectors():
    from . import connectors

    return await asyncio.to_thread(connectors.status, S().db)


@app.post("/api/connectors/{cid}")
async def save_connector(cid: str, body: dict):
    """Connect one: a key (kept in the Mac's Keychain), the Google client, or just on/off for the Mac apps."""
    from . import connectors

    s = S()
    if cid == "google":
        cl_id, cl_secret = str(body.get("client_id", "")).strip(), str(body.get("client_secret", "")).strip()
        if not re.match(r"^[\w.-]+\.apps\.googleusercontent\.com$", cl_id) or len(cl_secret) < 10:
            raise HTTPException(400, "That doesn't look like a Google Desktop-app Client ID and secret.")
        await asyncio.to_thread(connectors.secret_set, "google_client_id", cl_id)
        await asyncio.to_thread(connectors.secret_set, "google_client_secret", cl_secret)
        s.audit.log("permission", "google client saved", "for Gmail / Google Calendar")
        return {"ok": True}
    c = connectors.CONNECTORS.get(cid)
    if not c:
        raise HTTPException(404, "No such plugin")
    if c["kind"] == "token":
        try:
            value = connectors.check_token(cid, str(body.get("value", "")))
        except connectors.ConnectError as exc:
            raise HTTPException(400, str(exc)) from None
        await asyncio.to_thread(connectors.secret_set, cid, value)
    elif cid == "greviews":
        s.db.set_setting("google_reviews_wanted", True)
        if not s.db.get_setting("google_reviews_scope", False):
            return {"ok": True, "signin": True}
        connectors.set_on(s.db, cid, True)
    elif c["kind"] == "google":
        if not await asyncio.to_thread(connectors.secret_get, "google_refresh"):
            raise HTTPException(400, "Sign in with Google first.")
        connectors.set_on(s.db, cid, bool(body.get("on", True)))
    elif c["kind"] == "oauth":
        from . import bizconnect
        if not await asyncio.to_thread(bizconnect.connected, c["provider"]):
            raise HTTPException(400, f"Sign in with {bizconnect.OAUTH[c['provider']]['name']} first.")
        connectors.set_on(s.db, cid, bool(body.get("on", True)))
    else:
        connectors.set_on(s.db, cid, bool(body.get("on", True)))
    s.audit.log("permission", f"{cid} connected", "in the Plugins panel")
    return {"ok": True}


_EASY_WATCH: dict[str, asyncio.Task] = {}


@app.post("/api/connectors/{cid}/easy")
async def easy_connect(cid: str, request: Request):
    """One button: opens the right page(s) in your browser, then for 5 minutes Roxxe looks at what you copy. When it
    sees this service's key (and only text that looks exactly like one) it saves it in the Keychain and connects."""
    from . import connectors

    plan = connectors.EASY.get(cid)
    if not plan:
        raise HTTPException(404, "No easy connect for that one")
    s = S()
    port = request.url.port
    for i, url in enumerate(plan["open"]):
        if i:
            await asyncio.sleep(1.5)
        await asyncio.to_thread(winfix.open_url, url)
    old = _EASY_WATCH.pop(cid, None)
    if old:
        old.cancel()
    name = connectors.CONNECTORS[cid]["name"]

    async def watch():
        start_clip = await asyncio.to_thread(connectors.clipboard_text)
        got: dict = {}
        end = time.time() + 300
        while time.time() < end:
            await asyncio.sleep(0.7)
            text = await asyncio.to_thread(connectors.clipboard_text)
            if text == start_clip:
                continue
            for k, v in connectors.spot_keys(cid, text).items():
                if got.get(k) != v:
                    got[k] = v
                    if cid == "gmail" and len(got) < 2:
                        await s._broadcast({"type": "toast", "label": "Google", "text": "Got the Client ID. Now copy the Client secret."
                                            if "google_client_id" in got else "Got the secret. Now copy the Client ID."})
            if cid == "gmail" and len(got) == 2:
                for k, v in got.items():
                    await asyncio.to_thread(connectors.secret_set, k, v)
                url = await asyncio.to_thread(connectors.google_auth_url,
                                              f"http://127.0.0.1:{port}/api/connectors/google/callback")
                await asyncio.to_thread(winfix.open_url, url)
                await s._broadcast({"type": "toast", "label": "Google", "text": "Now sign in on Google's page in your browser."})
                s.audit.log("permission", "google client saved", "easy connect")
                return
            if cid in got:
                try:
                    value = connectors.check_token(cid, got[cid])
                except connectors.ConnectError:
                    continue
                await asyncio.to_thread(connectors.secret_set, cid, value)
                s.audit.log("permission", f"{cid} connected", "easy connect")
                await s._broadcast({"type": "toast", "label": name, "text": "Connected ✓"})
                await s._broadcast({"type": "connectors_changed"})
                return
        await s._broadcast({"type": "toast", "label": name, "text": "Stopped waiting. Press Connect to try again."})

    _EASY_WATCH[cid] = asyncio.create_task(watch())
    return {"watching": True, "steps": plan["steps"]}


@app.delete("/api/connectors/{cid}")
async def remove_connector(cid: str):
    from . import connectors

    s = S()
    c = connectors.CONNECTORS.get(cid)
    if cid == "greviews":
        connectors.set_on(s.db, cid, False)
        s.db.set_setting("google_reviews_wanted", False)
    elif cid == "google" or (c and c["kind"] == "google"):
        await asyncio.to_thread(connectors.google_disconnect, s.db)
    elif c and c["kind"] == "oauth":
        from . import bizconnect
        await asyncio.to_thread(bizconnect.disconnect, s.db, c["provider"])
    elif c and c["kind"] == "token":
        await asyncio.to_thread(connectors.secret_del, cid)
    elif c:
        connectors.set_on(s.db, cid, False)
    else:
        raise HTTPException(404, "No such plugin")
    s.audit.log("permission", f"{cid} disconnected", "in the Plugins panel")
    return {"ok": True}


@app.post("/api/connectors/google/start")
async def google_start(request: Request):
    """Opens Google's own sign-in page in your browser."""
    from . import connectors

    redirect = f"http://127.0.0.1:{request.url.port}/api/connectors/google/callback"
    try:
        url = await asyncio.to_thread(connectors.google_auth_url, redirect,
                                      bool(S().db.get_setting("google_reviews_wanted", False)))
    except connectors.ConnectError as exc:
        raise HTTPException(400, str(exc)) from None
    await asyncio.to_thread(winfix.open_url, url)
    return {"url": url}


# ---- Microsoft 365 and QuickBooks sign-in: their own page in your browser, keys kept in the Keychain -------------
@app.post("/api/connectors/oauth/{prov}/client")
async def oauth_client(prov: str, body: dict):
    from . import bizconnect, connectors

    try:
        await asyncio.to_thread(bizconnect.save_client, prov, str(body.get("client_id", "")), str(body.get("client_secret", "")))
    except connectors.ConnectError as exc:
        raise HTTPException(400, str(exc)) from None
    S().audit.log("permission", f"{prov} app saved", "in the Plugins panel")
    return {"ok": True}


@app.post("/api/connectors/oauth/{prov}/start")
async def oauth_start(prov: str, request: Request):
    from . import bizconnect, connectors

    redirect = f"http://localhost:{request.url.port}/oauth"
    try:
        url = await asyncio.to_thread(bizconnect.auth_url, prov, redirect)
    except connectors.ConnectError as exc:
        raise HTTPException(400, str(exc)) from None
    await asyncio.to_thread(winfix.open_url, url)
    return {"url": url, "redirect": redirect}


@app.get("/oauth", response_class=HTMLResponse)
async def oauth_callback(state: str = "", code: str = "", error: str = "", realmId: str = ""):  # noqa: N803
    from . import bizconnect, connectors

    def page(msg: str) -> str:
        return ("<!doctype html><meta charset=utf-8><title>Roxxe</title><body style=\"font:16px -apple-system;padding:40px;"
                "max-width:520px;margin:auto\"><h2>Roxxe</h2><p>" + html.escape(msg) + "</p></body>")

    if error or not code:
        return page("The sign-in was cancelled. You can close this tab.")
    prov = bizconnect.provider_of(state)
    try:
        who = await bizconnect.finish(S().db, state, code, realmId)
    except connectors.ConnectError as exc:
        return page(str(exc))
    S().audit.log("permission", f"{prov or 'account'} connected", who)
    await S()._broadcast({"type": "connectors_changed"})
    return page(f"Connected to {who}. You can close this tab and go back to Roxxe.")


async def _relay_loop(s):
    from . import teamrelay
    await teamrelay.loop(s)


@app.get("/api/team/remote")
async def team_remote_get():
    from . import teamrelay
    s = S()
    c = team.info(s.db)
    return {"on": bool(s.db.get_setting(teamrelay.SETTING, False)), "role": c.get("role"), "via": c.get("via", "")}


@app.post("/api/team/remote")
async def team_remote_set(body: dict):
    from . import teamrelay
    s = S()
    _owner_only(s.db, "turn Remote employees on or off")
    on = bool(body.get("on"))
    s.db.set_setting(teamrelay.SETTING, on)
    s.audit.log("permission", "remote employees " + ("on" if on else "off"), "locked team mailbox on roxxe.online")
    return {"on": on}


@app.get("/api/weekly")
async def weekly_get(force: int = 0):
    """The owner's Monday report (due says whether to show it on the start screen)."""
    from . import bizconnect, weekly

    s = S()
    if team.info(s.db).get("role") != "owner":
        return {"due": False}
    if not force and not weekly.due(s.db):
        return {"due": False}
    try:
        nums = await asyncio.wait_for(bizconnect.business_numbers(s.db), 12)
    except Exception:  # noqa: BLE001
        nums = {}
    r = await asyncio.to_thread(weekly.report, s.db, nums)
    return {"due": weekly.due(s.db), "report": r, "headline": weekly.headline(r), "lines": weekly.lines(r)[1:],
            "text": weekly.text(r)}


@app.post("/api/weekly/{what}")
async def weekly_act(what: str):
    from . import weekly

    s = S()
    _owner_only(s.db, "see the weekly report")
    if what == "seen":
        weekly.seen(s.db)
        return {"ok": True}
    if what == "save":
        r = await asyncio.to_thread(weekly.report, s.db, {})
        path = await asyncio.to_thread(weekly.save_page, r)
        await asyncio.to_thread(winfix.open_path, path)
        weekly.seen(s.db)
        return {"path": path}
    raise HTTPException(404, "No such action")


@app.get("/api/business/numbers")
async def business_numbers():
    from . import bizconnect

    return await bizconnect.business_numbers(S().db)


# ---- company setup (manager): type of business, details, accounts, website, first examples ----------------------
@app.get("/api/setup")
async def setup_get():
    from . import industries

    return {**await asyncio.to_thread(industries.setup_state, S().db), "industries": industries.choices()}


@app.post("/api/setup/{step}")
async def setup_step(step: str, body: dict):
    from . import industries, team

    s = S()
    if team.info(s.db).get("role") != "owner":
        raise HTTPException(403, "Only the manager can set up the company.")
    try:
        if step == "industry":
            added = industries.apply(s.db, str(body.get("key") or ""))
            s.audit.log("action", "starter kit used", str(body.get("key")))
            return {"ok": True, "added": added}
        if step == "details":
            p = industries.save_profile(s.db, body)
            site = p.get("website") or ""
            if site and body.get("study", True):
                from . import companybrain
                if (companybrain._store(s.db)["research"].get("url") or "") != site:
                    s.orchestrator._spawn(companybrain.research(s.orchestrator, site))
            return {"ok": True, "profile": p}
        if step == "wow":
            return await industries.wow(s.orchestrator, s.db)
        if step == "done":
            industries.mark(s.db, "done")
            return {"ok": True}
    except ValueError as exc:
        raise HTTPException(400, str(exc)) from None
    raise HTTPException(404, "No such step")


@app.get("/api/connectors/google/callback", response_class=HTMLResponse)
async def google_callback(state: str = "", code: str = "", error: str = ""):
    from . import connectors

    def page(msg: str) -> str:
        return ("<!doctype html><meta charset=utf-8><title>Roxxe</title><body style=\"font:16px -apple-system;padding:40px;"
                "max-width:520px;margin:auto\"><h2>Roxxe</h2><p>" + html.escape(msg) + "</p></body>")

    if error or not code:
        return page("Google sign-in was cancelled. You can close this tab.")
    try:
        who = await connectors.google_finish(S().db, state, code)
    except connectors.ConnectError as exc:
        return page(str(exc))
    S().audit.log("permission", "google connected", "Gmail and Google Calendar")
    return page(f"Connected to {who}. Gmail and Google Calendar are ready. You can close this tab and go back to Roxxe.")


@app.get("/api/news")
async def news_get():
    from . import newswatch

    return {"settings": newswatch.settings(S().db), "recent": (S().db.get_setting("news_log", []) or [])[-15:][::-1]}


@app.put("/api/news")
async def news_put(body: dict):
    from . import newswatch

    db = S().db
    cur = newswatch.settings(db)
    if "topics" in body:
        cur["topics"] = [str(t).strip()[:60] for t in body["topics"] if str(t).strip()][:20]
    for k in ("on", "general"):
        if k in body:
            cur[k] = bool(body[k])
    if "every_min" in body:
        cur["every_min"] = max(5, min(60, int(body["every_min"])))
    newswatch.save(db, cur)
    return {"settings": cur}


@app.get("/api/workflow-library")
async def workflow_library():
    mine = {x["key"] for x in (S().db.get_setting("shortcuts", []) or [])}
    return [{**w, "added": w["name"] in mine} for w in WORKFLOW_LIBRARY]


@app.post("/api/shortcuts")
async def add_shortcut(body: dict):
    """Add a shortcut (from the library, or imported from a file someone shared)."""
    from . import language

    name, text = str(body.get("name", "")).strip()[:40], str(body.get("text", "")).strip()[:500]
    if not name or not text:
        raise HTTPException(400, "A shortcut needs a name and what to do.")
    db = S().db
    key = S().orchestrator._sc_key(name)
    saved = [x for x in (db.get_setting("shortcuts", []) or []) if x["key"] != key]
    saved.append({"key": key, "name": name, "text": text})
    db.set_setting("shortcuts", saved)
    return {"ok": True, "understood": bool(language.plan(text, language.DialogState()))}


@app.delete("/api/shortcuts/{key}")
async def delete_shortcut(key: str):
    db = S().db
    db.set_setting("shortcuts", [x for x in (db.get_setting("shortcuts", []) or []) if x["key"] != key])
    return {"ok": True}


# ---- bots ------------------------------------------------------------------------------------------------
@app.get("/api/bots")
async def list_bots():
    from . import bots

    return {"bots": [bots.public(b) for b in bots.all_bots(S().db)], "templates": [{**t, "glyph": bots.glyph_for(t), "glyph_path": bots.GLYPH_PATHS[bots.glyph_for(t)]} for t in bots.TEMPLATES], "missions": bots.MISSIONS, "mission_glyphs": {m: bots.GLYPH_PATHS[g] for m, g in bots._MISSION_GLYPH.items()},
            "colors": bots.COLORS, "max": bots.MAX_BOTS}


@app.post("/api/bots")
async def save_bot(body: dict):
    """Create a bot, or update one (pass its id). The schedule can be {days, time} or words like 'every friday at 5pm'."""
    from . import bots

    spec = {k: body.get(k) for k in ("id", "name", "emoji", "color", "job", "style", "web", "uses", "paused", "mission")}
    if not str(spec.get("job") or "").strip():
        raise HTTPException(400, "Tell the bot what its job is.")
    sched = body.get("schedule")
    if isinstance(sched, str):
        sched = bots.schedule_from(sched) if sched.strip() else None
    if isinstance(sched, dict):
        days = [int(d) for d in (sched.get("days") or []) if str(d).isdigit() and 0 <= int(d) <= 6]
        tm = str(sched.get("time") or "")
        sched = {"days": sorted(set(days)), "time": tm} if days and re.fullmatch(r"\d{2}:\d{2}", tm) else None
    spec["schedule"] = sched
    try:
        bot = bots.make(S().db, spec)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    S().orchestrator.bot_chat_for(bot)  # every bot has its own chat
    await S().orchestrator._bots_changed()
    return {"bot": bots.public(next((b for b in bots.all_bots(S().db) if b["id"] == bot["id"]), bot))}


@app.delete("/api/bots/{bot_id}")
async def remove_bot(bot_id: str):
    from . import bots

    ok = bots.delete(S().db, bot_id)
    await S().orchestrator._bots_changed()
    return {"ok": ok}


@app.post("/api/bots/{bot_id}/run")
async def run_bot_now(bot_id: str, body: dict | None = None):
    """Run a bot now (the Run button). Returns what it said; it's also saved as a chat."""
    from . import bots

    bot = next((b for b in bots.all_bots(S().db) if b["id"] == bot_id), None)
    if not bot:
        raise HTTPException(404, "That bot doesn't exist any more.")
    o = S().orchestrator

    async def quiet(ev):
        return None

    reply = await o.run_bot(bot, str((body or {}).get("ask") or "")[:500], quiet)
    text = str(reply)
    conv = o.bot_chat_for(bot)  # what it found goes in its own chat
    o._save_message(conv, "assistant", text, {"source": "pc", "model": "bot", "bot": bot["id"]})
    return {"text": text, "conversation_id": conv, "bot": bots.public(
        next((b for b in bots.all_bots(S().db) if b["id"] == bot_id), bot))}


@app.post("/api/tasks/{task_id}/done")
async def task_done(task_id: int):
    S().db.execute("UPDATE tasks SET done = 1 WHERE id = ?", (task_id,))
    return {"ok": True}


@app.get("/api/activity")
async def activity(category: str | None = None, limit: int = 300):
    return S().audit.recent(min(limit, 2000), category)


@app.get("/api/activity/export")
async def activity_export():
    data = json.dumps(S().audit.export(), indent=2)
    return Response(data, media_type="application/json",
                    headers={"Content-Disposition": "attachment; filename=click-activity-log.json"})


# ---- pairing ------------------------------------------------------------------------------------------------------
@app.post("/api/pair/start")
async def pair_start():
    return S().pairing.start()


class PairComplete(BaseModel):
    code: str
    pc_id: str
    name: str
    port: int
    cert_pem: str


@app.post("/api/pair/complete")
async def pair_complete(body: PairComplete, request: Request):
    s = S()
    host = request.client.host if request.client else ""
    try:
        res = s.pairing.complete(body.code, body.pc_id, body.name, host, body.port, body.cert_pem)
    except PermissionError as exc:
        raise HTTPException(403, str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(400, f"Invalid certificate: {exc}") from exc
    await s._broadcast({"type": "paired", "pc_name": body.name})
    return res


@app.post("/api/pair/unpair")
async def unpair():
    s = S()
    s.pairing.unpair()
    if s.link.ws:
        await s.link.ws.close()
    await s._broadcast(s.status())
    return {"ok": True}


# ---- chat WebSocket ------------------------------------------------------------------------------------------------
def _needs_seat(db) -> bool:
    return team.needs_seat(db)


def _signed_out(db) -> bool:
    from . import login as _login
    return _login.locked(db)


@app.websocket("/ws")
async def chat_ws(ws: WebSocket):
    if _from_outside(ws.headers):  # browsers let any website open a socket to this Mac: only Roxxe's own window may
        await ws.close(code=4403)
        return
    if UI_HASH and not _valid_session(ws.cookies.get("click_session")):
        await ws.close(code=4401)
        return
    await ws.accept()
    s = S()
    s.sockets.add(ws)
    state: TurnState | None = None
    turn_task: asyncio.Task | None = None
    incognito_key = f"incog-{uuid.uuid4().hex}"

    async def send(event: dict):
        await s.send_to(ws, event)

    await send(s.status())
    try:
        while True:
            msg = json.loads(await ws.receive_text())
            kind = msg.get("type")
            if kind == "send" or kind == "command":
                text_in = str(msg.get("text", ""))[:20000]
                running = bool(turn_task and not turn_task.done())
                if running or kind == "command":
                    if _STOP_RE.match(text_in.strip()):
                        await stop_all_turns(s)  # "stop" / "cancel" / "never mind" while it's working
                        continue
                    cmd = _lesson_cmd(text_in) if s.orchestrator.lesson_active else None
                    if cmd:
                        s.orchestrator.lesson_cmds.append(cmd)  # a Terminal lesson (run here) reads these
                        await s.link.send_event("system", "lesson_cmd", {"cmd": cmd})
                        if cmd == "stop":
                            await stop_all_turns(s)
                        continue
                    if s.orchestrator.lesson_active:
                        # a question in the middle of a lesson: answer it alongside (the lesson keeps going)
                        async def side(m=msg, t=text_in, sid=uuid.uuid4().hex[:8]):
                            # its own answer bubble (tagged "side"): never mixed into the lesson's words
                            async def side_send(ev):
                                if ev.get("type") in ("done", "conversation", "status"):
                                    return
                                await send({**ev, "side": sid})
                            await send({"type": "side_start", "side": sid, "question": t[:2000]})
                            st = TurnState()
                            st.brief = True
                            try:
                                await s.orchestrator.handle(send=side_send, text=t, conversation_id=m.get("conversation_id"),
                                                            upload_ids=[], incognito_key=None, state=st)
                            finally:
                                await send({"type": "side_done", "side": sid})
                        asyncio.create_task(side())
                        continue
                    if running:
                        await send({"type": "error", "message": "Still working on the last one. Press Stop first."})
                        continue
                if kind == "send" and _signed_out(s.db):
                    await send({"type": "token", "text": "You're signed out. Open the full chat and sign in with your email and password first."})
                    await send({"type": "done", "source": "", "model": ""})
                    continue
                if kind == "send" and _needs_seat(s.db):  # nothing works until a seat code is typed in
                    await send({"type": "token", "text": "Set up Roxxe first: open the full chat. Managers type their early access code. If you were invited, open the invite link from your manager."})
                    await send({"type": "done", "source": "", "model": ""})
                    continue
                state = TurnState()
                state.brief = bool(msg.get("brief"))  # the small Ask box: short answers
                state.routine = bool(msg.get("routine"))  # a routine you set up (approved when you made it)
                incog = incognito_key if msg.get("incognito") else None

                async def run_turn(m=msg, st=state, ik=incog):
                    live = {"conv": m.get("conversation_id"), "question": str(m.get("text", ""))[:2000], "answer": "",
                            "tools": []}

                    async def turn_send(event: dict, _live=live):
                        """Send to this window, and mirror the answer to any other window watching this chat
                        (the full chat opened while the small chat's answer is still coming in)."""
                        await send(event)
                        kind_ = event.get("type")
                        if kind_ == "conversation":
                            _live["conv"] = event.get("id")
                        elif kind_ == "token":
                            _live["answer"] += event.get("text", "")
                        elif kind_ == "tool":
                            _live["tools"].append(event)
                        if _live["conv"]:
                            s.live_turns[_live["conv"]] = _live
                            for other in list(s.watchers.get(_live["conv"], ())):
                                if other is not ws:
                                    await s.send_to(other, event)
                        if kind_ == "done" and _live["conv"]:
                            s.live_turns.pop(_live["conv"], None)

                    try:
                        await s.orchestrator.handle(
                            send=turn_send, text=str(m.get("text", ""))[:20000],
                            conversation_id=m.get("conversation_id"),
                            upload_ids=[int(u) for u in m.get("uploads", [])][:10],
                            incognito_key=ik, state=st)
                        if not ik:
                            asyncio.create_task(_rule_watch(s, send, live["question"], live["answer"]))
                    except asyncio.CancelledError:
                        await turn_send({"type": "done", "source": "", "model": "", "stopped": True})
                    except Exception as exc:  # noqa: BLE001
                        log.exception("turn failed")
                        await turn_send({"type": "error", "message": f"Something went wrong: {exc}"})
                        await turn_send({"type": "done", "source": "", "model": ""})
                    finally:
                        s.turns.discard(entry)

                turn_task = asyncio.create_task(run_turn())
                entry = (turn_task, state)
                s.turns.add(entry)
            elif kind != "stop" and _signed_out(s.db):
                continue
            elif kind == "typing":
                try:  # typing in the chat: wake Roxxe's brain now, so it's ready when you press Return
                    from companion import rest as _rest  # noqa: PLC0415 - only inside the Mac app

                    if _rest.resting():
                        _rest.wake("you started typing")
                except Exception:  # noqa: BLE001
                    pass
                if not (turn_task and not turn_task.done()):
                    partial = str(msg.get("text", ""))[:2000]
                    conv_id = msg.get("conversation_id")
                    # work out the answer while they type (questions only; nothing is done before Enter)
                    asyncio.create_task(s.orchestrator.speculate(conv_id, partial, send, bool(msg.get("brief"))))
                    if not s.orchestrator.fast and not s.orchestrator._speculable(partial):
                        asyncio.create_task(s.orchestrator.prewarm(conv_id, partial))
            elif kind == "watch":
                # this window shows a chat whose answer may still be coming in from another window
                conv = msg.get("conversation_id")
                for subs in s.watchers.values():
                    subs.discard(ws)
                if conv:
                    s.watchers.setdefault(conv, set()).add(ws)
                    live = s.live_turns.get(conv)
                    if live:
                        await send({"type": "live_turn", "conversation_id": conv, "question": live["question"],
                                    "answer": live["answer"], "tools": live["tools"][-3:]})
            elif kind == "stop":
                await stop_all_turns(s)
            elif kind == "confirm":
                s.broker.resolve(str(msg.get("id")), str(msg.get("decision")))
            elif kind == "cancel_image":
                await s.images.cancel(str(msg.get("job_id")))
            elif kind == "regenerate_image":
                async def regen(image_id=int(msg.get("image_id", 0))):
                    try:
                        await s.images.regenerate(image_id, send)
                    except Exception as exc:  # noqa: BLE001
                        await send({"type": "error", "message": f"Couldn't regenerate: {exc}"})
                asyncio.create_task(regen())
            elif kind == "new_chat" and msg.get("previous_id"):
                await s.orchestrator.summarize_previous(int(msg["previous_id"]))
            elif kind == "end_incognito":
                s.orchestrator.incognito_sessions.pop(incognito_key, None)
                incognito_key = f"incog-{uuid.uuid4().hex}"
    except WebSocketDisconnect:
        pass
    finally:
        s.sockets.discard(ws)
        for subs in s.watchers.values():
            subs.discard(ws)
        s.socket_locks.pop(ws, None)
        # A closed tab (or a phone going to sleep) doesn't stop the answer: it finishes and is saved,
        # so it's there when the chat is reopened. Only the Stop button cancels.
        if not (turn_task and not turn_task.done()):
            s.orchestrator.incognito_sessions.pop(incognito_key, None)
