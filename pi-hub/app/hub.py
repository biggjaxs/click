"""Roxxe for Business: the Team Hub, the place where every Roxxe in a company is connected.

The owner's Roxxe keeps everything (chat channels, direct messages, announcements with read receipts, polls,
shout-outs, assigned tasks and training, the shared prompt library and the company handbook). Employees' Roxxes talk to
it over the office Wi-Fi through the same team door as the AI License results (team.py), with their member token.
Nothing goes to the internet. The owner's phone can join as a remote (see phone_*).
"""
from __future__ import annotations

import hashlib
import hmac
import logging
import re
import secrets
import time

from . import team

log = logging.getLogger("click.hub")

KEY = "hub"
CACHE = "hub_cache"            # an employee's last copy (for offline reading and pop-up cards)
SEEN = "hub_seen"              # the newest item id this Roxxe has shown a card for
DEFAULT_CHANNELS = ["general", "help", "wins"]
MAX_MSGS = 1500
ONLINE_S = 90
OWNER = "owner"


# ------------------------------------------------------------------------------------------------- the owner's store
def _store(db) -> dict:
    s = db.get_setting(KEY, None) or {}
    s.setdefault("seq", 0)
    s.setdefault("channels", list(DEFAULT_CHANNELS))
    for k in ("msgs", "prompts", "tasks", "handbook", "phones"):
        s.setdefault(k, [])
    s.setdefault("seen", {})    # person -> {channel: the last message id they've seen} (for unread counts)
    s.setdefault("rules", "")   # the owner's company AI rules: every Roxxe on the team follows them
    return s


def _save(db, s: dict) -> None:
    s["msgs"] = s["msgs"][-MAX_MSGS:]
    db.set_setting(KEY, s)


def _next(s: dict) -> int:
    s["seq"] += 1
    return s["seq"]


def _clean(text, n: int) -> str:
    return re.sub(r"[\x00-\x08\x0b-\x1f]", "", str(text or "")).strip()[:n]


def _people(db) -> dict:
    """id -> {name, job_role, online} for everyone on the team (the owner is 'owner')."""
    c = team.info(db)
    now = time.time()
    out = {OWNER: {"name": c.get("your_name", "Owner"), "job_role": c.get("job_role", "Owner or manager"),
                   "online": True, "owner": True}}
    for did, m in (c.get("members") or {}).items():
        out[did] = {"name": m["name"], "job_role": m.get("job_role", ""), "online": now - (m.get("last_seen") or 0) < ONLINE_S}
    return out


def dm_channel(a: str, b: str) -> str:
    return "dm:" + ":".join(sorted([a, b]))


def _can_see(msg: dict, me: str) -> bool:
    ch = msg.get("ch", "")
    return not ch.startswith("dm:") or me in ch.split(":")[1:]


def _for_me(task: dict, me: str) -> bool:
    return task.get("to") in ("all", me) or me == OWNER


# ------------------------------------------------------------------------------------------------------ what you see
def view(db, me: str, since: int = 0) -> dict:
    s = _store(db)
    people = _people(db)
    msgs = [m for m in s["msgs"] if m["id"] > since and _can_see(m, me)]
    if not since:
        msgs = msgs[-400:]
    out_msgs = []
    for m in msgs:
        m = dict(m)
        if m.get("kind") == "poll":
            counts = [0] * len(m.get("options") or [])
            for v in (m.get("votes") or {}).values():
                if 0 <= v < len(counts):
                    counts[v] += 1
            m["counts"], m["my_vote"] = counts, (m.get("votes") or {}).get(me)
            m.pop("votes", None)
        if m.get("kind") == "announce":
            reads = m.get("reads") or {}
            m["read_by_me"] = me in reads or m.get("by") == me
            if me == OWNER:  # read receipts are for the owner
                m["read_by"] = [people[d]["name"] for d in reads if d in people]
                m["not_read"] = [p["name"] for d, p in people.items() if d not in reads and d != m.get("by") and d != OWNER]
            m.pop("reads", None)
        out_msgs.append(m)
    tasks = []
    for t in s["tasks"]:
        if not _for_me(t, me):
            continue
        t = dict(t)
        done = t.pop("done", {}) or {}
        t["done_by_me"] = me in done
        if me == OWNER:
            targets = [d for d in people if d != OWNER] if t["to"] == "all" else [t["to"]]
            t["progress"] = [{"name": people[d]["name"], "done": d in done} for d in targets if d in people]
        tasks.append(t)
    prompts = []
    for p in s["prompts"]:
        p = dict(p)
        stars = p.pop("stars", {}) or {}
        p["stars"], p["starred"] = len(stars), me in stars
        prompts.append(p)
    prompts.sort(key=lambda p: (-p.get("pinned", 0), -p["stars"], -p["ts"]))
    seen = s["seen"].get(me, {})
    unread: dict[str, int] = {}
    for m in s["msgs"]:
        ch = m.get("ch", "")
        if m.get("by") != me and m.get("kind") in ("msg", "poll", "shoutout") and _can_see(m, me) and m["id"] > seen.get(ch, 0):
            unread[ch] = unread.get(ch, 0) + 1
    return {"me": me, "owner": me == OWNER, "company_name": team.info(db).get("company_name"), "seq": s["seq"],
            "unread": unread, "rules": s["rules"], "rulebook": s.get("rulebook"), "workflows": s.get("workflows") or [],
            "training": {k: v for k, v in (s.get("training") or {}).items() if k != "source"},
            "channels": s["channels"], "msgs": out_msgs, "tasks": tasks, "prompts": prompts, "handbook": s["handbook"],
            "people": [{"id": d, **p} for d, p in people.items()]}


# ---------------------------------------------------------------------------------------------------- doing things
OWNER_ONLY = {"announce", "task", "task_delete", "handbook", "handbook_delete", "channel", "nudge", "pin_prompt",
              "delete_msg", "rules", "channel_delete"}


def act(db, me: str, body: dict) -> tuple[int, dict]:
    """One change to the Hub by `me` (the owner, or a member's device id). Returns (status, result)."""
    a = str(body.get("action", ""))
    if a in OWNER_ONLY and me != OWNER:
        return 403, {"detail": "Only the owner can do that."}
    s = _store(db)
    people = _people(db)
    if me not in people:
        return 403, {"detail": "Not on this team."}
    name = people[me]["name"]
    now = time.time()
    text = _clean(body.get("text"), 4000)

    def add_msg(**m):
        m = {"id": _next(s), "ts": now, "by": me, "name": name, **m}
        s["msgs"].append(m)
        return m

    if a == "post":
        ch = str(body.get("ch") or "general")
        to = str(body.get("to") or "")
        if to:
            if to not in people or to == me:
                return 400, {"detail": "That person isn't on the team."}
            ch = dm_channel(me, to)
        elif ch not in s["channels"]:
            return 400, {"detail": "No such channel."}
        if not text:
            return 400, {"detail": "Type a message first."}
        m = add_msg(ch=ch, kind="msg", text=text)
    elif a == "announce":
        if not text:
            return 400, {"detail": "Type the announcement first."}
        m = add_msg(ch="announcements", kind="announce", text=text, important=bool(body.get("important")), reads={})
    elif a == "poll":
        opts = [_clean(o, 80) for o in (body.get("options") or []) if _clean(o, 80)][:6]
        if not text or len(opts) < 2:
            return 400, {"detail": "A poll needs a question and at least 2 choices."}
        ch = str(body.get("ch") or "general")
        m = add_msg(ch=ch if ch in s["channels"] else "general", kind="poll", text=text, options=opts, votes={})
    elif a == "vote":
        m = next((x for x in s["msgs"] if x["id"] == body.get("id") and x.get("kind") == "poll"), None)
        if not m or not _can_see(m, me):
            return 404, {"detail": "That poll is gone."}
        i = int(body.get("choice", -1))
        if not 0 <= i < len(m["options"]):
            return 400, {"detail": "Pick one of the choices."}
        m.setdefault("votes", {})[me] = i
    elif a == "shoutout":
        to = str(body.get("to") or "")
        if to not in people or to == me or not text:
            return 400, {"detail": "Pick a teammate and say what they did."}
        m = add_msg(ch="wins", kind="shoutout", text=text, to=to, to_name=people[to]["name"])
    elif a == "read":
        ids = set(body.get("ids") or [])
        for m in s["msgs"]:
            if m["id"] in ids and m.get("kind") == "announce":
                m.setdefault("reads", {}).setdefault(me, now)
    elif a == "delete_msg":
        s["msgs"] = [m for m in s["msgs"] if m["id"] != body.get("id")]
    elif a == "task":
        to = str(body.get("to") or "all")
        if to != "all" and to not in people or not text:
            return 400, {"detail": "Say what the task is and who it's for."}
        s["tasks"].append({"id": _next(s), "ts": now, "to": to, "to_name": "Everyone" if to == "all" else people[to]["name"],
                           "text": text, "due": _clean(body.get("due"), 20), "kind": body.get("kind") if body.get("kind") in ("task", "training") else "task",
                           "ask": _clean(body.get("ask"), 200), "done": {}})
    elif a == "task_done":
        t = next((x for x in s["tasks"] if x["id"] == body.get("id") and _for_me(x, me)), None)
        if not t:
            return 404, {"detail": "That task is gone."}
        if body.get("undo"):
            t["done"].pop(me, None)
        else:
            t["done"][me] = now
    elif a == "task_delete":
        s["tasks"] = [t for t in s["tasks"] if t["id"] != body.get("id")]
    elif a == "nudge":
        # everyone who hasn't finished their AI License gets the training as a task, plus a friendly direct message
        from .team import status_of
        c = team.info(db)
        due = _clean(body.get("due"), 20)
        n = 0
        for did, mem in (c.get("members") or {}).items():
            st, _ = status_of(mem.get("progress") or {})
            if st in ("licensed",):
                continue
            n += 1
            if not any(t for t in s["tasks"] if t.get("kind") == "training" and t["to"] == did and did not in t["done"]):
                s["tasks"].append({"id": _next(s), "ts": now, "to": did, "to_name": mem["name"], "kind": "training",
                                   "text": "Finish your AI License" + (" (renew it)" if st in ("expired", "expiring") else ""),
                                   "due": due, "ask": "continue my AI license", "done": {}})
            add_msg(ch=dm_channel(OWNER, did), kind="msg", nudge=True,
                    text=_clean(body.get("text"), 600) or f"Hi {mem['name'].split()[0]}! Friendly reminder to finish your AI "
                    f"License{(' by ' + due) if due else ''}. Say \u201ccontinue my AI license\u201d to Roxxe. Thank you!")
        _save(db, s)
        return 200, {"ok": True, "nudged": n}
    elif a == "prompt":
        title = _clean(body.get("title"), 80)
        if not title or not text:
            return 400, {"detail": "Give the prompt a name and the words."}
        s["prompts"] = [p for p in s["prompts"] if not (body.get("tool") and p.get("tool") and p["title"].lower() == title.lower())]
        s["prompts"].append({"id": _next(s), "ts": now, "title": title, "text": text[:1500], "by": me, "name": name,
                             "role": people[me].get("job_role", ""), "stars": {}, "pinned": 0,
                             **({"tool": True, "ask": _clean(body.get("ask"), 200)} if body.get("tool") else {})})
    elif a == "star":
        p = next((x for x in s["prompts"] if x["id"] == body.get("id")), None)
        if not p:
            return 404, {"detail": "That prompt is gone."}
        if me in p["stars"]:
            p["stars"].pop(me)
        else:
            p["stars"][me] = now
    elif a == "pin_prompt":
        p = next((x for x in s["prompts"] if x["id"] == body.get("id")), None)
        if p:
            p["pinned"] = 0 if p.get("pinned") else 1
    elif a == "delete_prompt":
        p = next((x for x in s["prompts"] if x["id"] == body.get("id")), None)
        if not p or (p["by"] != me and me != OWNER):
            return 403, {"detail": "Only the person who shared it (or the owner) can remove it."}
        s["prompts"].remove(p)
    elif a == "handbook":
        title = _clean(body.get("title"), 100)
        if not title or not text:
            return 400, {"detail": "A handbook page needs a title and some text."}
        page = next((p for p in s["handbook"] if p["id"] == body.get("id")), None)
        if page:
            page.update(title=title, text=_clean(body.get("text"), 20000), ts=now)
        else:
            s["handbook"].append({"id": _next(s), "ts": now, "title": title, "text": _clean(body.get("text"), 20000)})
    elif a == "seen":
        ch = str(body.get("ch") or "")
        if ch:
            top = max([m["id"] for m in s["msgs"] if m.get("ch") == ch] or [0])
            s["seen"].setdefault(me, {})[ch] = top
    elif a == "rules":
        s["rules"] = _clean(body.get("text"), 3000)
    elif a == "channel_delete":
        ch = str(body.get("ch") or "")
        if ch in DEFAULT_CHANNELS or ch not in s["channels"]:
            return 400, {"detail": "That channel can't be removed."}
        s["channels"].remove(ch)
        s["msgs"] = [m for m in s["msgs"] if m.get("ch") != ch]
    elif a == "handbook_delete":
        s["handbook"] = [p for p in s["handbook"] if p["id"] != body.get("id")]
    elif a == "channel":
        ch = re.sub(r"[^a-z0-9-]", "", str(body.get("name", "")).lower().replace(" ", "-"))[:24]
        if not ch or ch in s["channels"] or ch == "announcements":
            return 400, {"detail": "Pick a new, short channel name."}
        s["channels"].append(ch)
    else:
        return 400, {"detail": "Unknown action."}
    _save(db, s)
    if a == "announce" and len(text) >= 20:
        from . import companybrain

        companybrain.add_fact(db, "history", f"Announced {time.strftime('%b %-d, %Y')}: {text[:600]}", src="announcement", conf=3)
    if a in ("handbook", "handbook_delete"):
        from . import companybrain

        companybrain.handbook_sync(db)  # the handbook is part of the Company Brain
    return 200, {"ok": True}


def company_rules(db) -> str:
    """The owner's company AI rules (the owner's own copy, or an employee's last copy from the owner)."""
    c = team.info(db)
    if c.get("role") == "owner":
        return str(_store(db).get("rules") or "").strip()
    if c.get("role") == "employee":
        return str((db.get_setting(CACHE, None) or {}).get("rules") or "").strip()
    return ""


# ------------------------------------------------------------------------------------------------------ the team door
def member_of(db, auth: str, device_id: str) -> str | None:
    c = team.info(db)
    m = (c.get("members") or {}).get(str(device_id or ""))
    token = (auth or "").removeprefix("Bearer ").strip()
    if c.get("role") != "owner" or not m or not token or not hmac.compare_digest(m["token"], token):
        return None
    m["last_seen"] = time.time()
    team._save(db, c)
    return str(device_id)


def door(db, auth: str, body: dict) -> tuple[int, dict]:
    """What an employee's Roxxe asks the owner's: {"action": "view", "since": n} or any act()."""
    me = member_of(db, auth, body.get("device_id"))
    if not me:
        return 403, {"detail": "Not on this team."}
    if body.get("action") == "view":
        return 200, view(db, me, int(body.get("since") or 0))
    return act(db, me, body)


# ---------------------------------------------------------------------------------------------- this Roxxe's side
async def local(db, body: dict) -> tuple[int, dict]:
    """The chat window's Hub calls. The owner's Roxxe answers itself; an employee's asks the owner's."""
    import httpx

    c = team.info(db)
    if c.get("role") == "owner":
        if body.get("action") == "view":
            return 200, view(db, OWNER, int(body.get("since") or 0))
        return act(db, OWNER, body)
    if c.get("role") != "employee" or not c.get("joined"):
        return 409, {"detail": "Join your company first (My Training)."}
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            r = await client.post(f"http://{c['owner_address']}/team/hub", json={**body, "device_id": c["device_id"]},
                                  headers={"Authorization": f"Bearer {c['token']}"})
        data = r.json()
    except Exception:  # noqa: BLE001
        cached = db.get_setting(CACHE, None)
        if body.get("action") == "view" and cached:
            return 200, {**cached, "offline": True}
        return 503, {"detail": "Can't reach your company's Roxxe right now. Are you on the office Wi-Fi?"}
    if r.status_code == 200 and body.get("action") == "view" and not body.get("since"):
        db.set_setting(CACHE, data)
    return r.status_code, data


def cards_for(db, v: dict) -> list[dict]:
    """New things that deserve a pop-up card on this Mac: announcements, tasks, shout-outs and messages to me."""
    me = v["me"]
    seen = int(db.get_setting(SEEN, 0) or 0)
    if not seen:  # the first look: don't pop up the whole history
        db.set_setting(SEEN, v["seq"])
        return []
    cards = []
    for m in v["msgs"]:
        if m["id"] <= seen or m.get("by") == me:
            continue
        if m["kind"] == "announce" and not m.get("read_by_me"):
            cards.append({"kind": "team", "say": f"{'Important: ' if m.get('important') else ''}{m['name']} announced: {m['text'][:220]}",
                          "label": "Got it", "question": "show team announcements"})
        elif m["kind"] == "shoutout" and m.get("to") == me:
            cards.append({"kind": "team", "say": f"Shout-out from {m['name']}: {m['text'][:200]}", "info": True, "label": ""})
        elif m["kind"] == "poll":
            cards.append({"kind": "team", "say": f"{m['name']} asks the team: {m['text'][:200]}", "label": "Answer it",
                          "question": "open the team hub"})
        elif m["ch"].startswith("dm:") or (me == OWNER and m["ch"] == "help"):
            where = "asked in #help" if m["ch"] == "help" else "sent you a message"
            cards.append({"kind": "team", "say": f"{m['name']} {where}: {m['text'][:200]}", "label": "Reply",
                          "question": "open the team hub"})
    for t in v["tasks"]:
        if t["id"] > seen and not t.get("done_by_me") and me != OWNER:
            cards.append({"kind": "team", "say": f"New {'training' if t['kind'] == 'training' else 'task'} for you: {t['text']}"
                          + (f" (by {t['due']})" if t.get("due") else ""), "label": "Start it" if t.get("ask") else "Got it",
                          "question": t.get("ask") or "show my team tasks"})
    db.set_setting(SEEN, v["seq"])
    return cards[-4:]


async def check(services) -> None:
    """Called by the team loop: pop up anything new from the team."""
    db = services.db
    c = team.info(db)
    if c.get("role") not in ("owner", "employee"):
        return
    code, v = await local(db, {"action": "view"})
    if code != 200 or v.get("offline"):
        return
    if c.get("role") == "employee":
        try:
            from . import rulebook

            await rulebook.install_workflows(services)  # the team's workflows in this Mac's skill library
        except Exception:  # noqa: BLE001
            log.info("team workflows", exc_info=True)
    for card in cards_for(db, v):
        if getattr(services, "memory", None) and getattr(services.memory, "suggest", None):
            await services.memory.suggest(card)


# ------------------------------------------------------------------------------------------- chat: the Hub in words
ANNOUNCEMENTS_RE = re.compile(r"^\s*(show|read|open|see)\s+(the\s+|my\s+)?(team\s+)?announcements?\b", re.I)
CATCHUP_RE = re.compile(r"^\s*(what did i miss|catch me up|any(thing)? new (from|on|in) (the )?team|team (news|updates?))\b", re.I)
TASKS_RE = re.compile(r"^\s*(show|what are|list)\s+(my\s+)?(team\s+)?tasks\b", re.I)
OPEN_RE = re.compile(r"^\s*open (the |my )?(team )?hub\b", re.I)
ANNOUNCE_RE = re.compile(r"^\s*(announce|tell (everyone|the team|my team|all staff))\b[:,]?\s*(?P<what>.+)", re.I | re.S)
POST_IT_RE = re.compile(r"^\s*(post it|send it to (everyone|the team)|yes,? post it)\W*$", re.I)
HANDBOOK_Q_RE = re.compile(r"\b(our|company'?s?|the shop'?s?|the store'?s?|we)\b", re.I)


def _lines(items: list[str]) -> str:
    return "\n".join(f"- {x}" for x in items)


async def chat(orch, text: str):
    """Team commands in the chat. Returns the answer text, or None if it isn't a team message."""
    db = orch.deps.db
    c = team.info(db)
    if c.get("role") not in ("owner", "employee"):
        return None
    owner = c.get("role") == "owner"
    t = text.strip()

    if owner and POST_IT_RE.match(t):
        draft = db.get_setting("hub_draft", None)
        if draft and time.time() - draft.get("ts", 0) < 1800:
            code, out = await local(db, {"action": "announce", "text": draft["text"]})
            db.set_setting("hub_draft", None)
            return "Posted to everyone. You'll see who has read it in **Team \u2192 Announcements**." if code == 200 else out.get("detail")
        return None
    m = ANNOUNCE_RE.match(t) if owner else None
    if m:
        what = m.group("what").strip()
        draft = what[:1].upper() + what[1:]
        try:
            out = await orch._wait_model(orch._small_model(
                "Rewrite this as a short, clear, friendly announcement from a small-business owner to their team. "
                "Keep every fact (dates, times, names). 1-3 sentences. No greeting line, no sign-off, no emoji.\n\n"
                f"Note: {what}", 140, "medium"), 12)
            draft = (out or "").strip().strip('"') or draft
        except Exception:  # noqa: BLE001
            pass
        db.set_setting("hub_draft", {"text": draft, "ts": time.time()})
        return f"Here's your announcement:\n\n> {draft}\n\nSay **post it** to send it to everyone, or tell me what to change."

    if OPEN_RE.match(t):
        return "Your team is in **Team** on the left: chat, announcements, tasks, shared prompts and the handbook."

    if ANNOUNCEMENTS_RE.match(t) or CATCHUP_RE.match(t) or TASKS_RE.match(t):
        code, v = await local(db, {"action": "view"})
        if code != 200:
            return v.get("detail", "I can't reach your team right now.")
        me = v["me"]
        anns = [m for m in v["msgs"] if m["kind"] == "announce"]
        unread = [m for m in anns if not m.get("read_by_me")]
        tasks = [x for x in v["tasks"] if not x.get("done_by_me")] if not owner else []
        if unread:
            await local(db, {"action": "read", "ids": [m["id"] for m in unread]})
        if TASKS_RE.match(t):
            if not tasks:
                return "No open tasks from your team. \u2713"
            return "Your open tasks:\n" + _lines([f"{x['text']}" + (f" (by {x['due']})" if x.get("due") else "") for x in tasks])
        if ANNOUNCEMENTS_RE.match(t):
            show = unread or anns[-3:]
            if not show:
                return "No announcements yet."
            return ("New announcements:\n" if unread else "Latest announcements:\n") + _lines(
                [f"**{m['name']}**: {m['text']}" for m in show[-6:]])
        # catch me up: what happened since this person last caught up (or the last day)
        since = float(db.get_setting("hub_caught_up", 0) or 0) or time.time() - 86400
        db.set_setting("hub_caught_up", time.time())
        recent = [m for m in v["msgs"] if m["ts"] > since and m.get("by") != me]
        if not recent and not unread and not tasks:
            return "You're all caught up. Nothing new from the team. \u2713"
        parts = []
        if unread:
            parts.append("**Announcements**\n" + _lines([f"{m['name']}: {m['text']}" for m in unread[-5:]]))
        if tasks:
            parts.append("**Your tasks**\n" + _lines([x["text"] + (f" (by {x['due']})" if x.get("due") else "") for x in tasks[:6]]))
        mine = [m for m in recent if m["ch"].startswith("dm:")]
        if mine:
            parts.append("**Messages to you**\n" + _lines([f"{m['name']}: {m['text'][:160]}" for m in mine[-5:]]))
        chatter = [m for m in recent if m["kind"] in ("msg", "poll", "shoutout") and not m["ch"].startswith("dm:")]
        if chatter:
            gist = ""
            try:
                convo = "\n".join(f"#{m['ch']} {m['name']}: {m['text'][:200]}" for m in chatter[-40:])
                gist = await orch._wait_model(orch._small_model(
                    "Summarize this team chat for someone who missed it, in 2-4 short bullet points (start each with '- '). "
                    "Only facts from the chat.\n\n" + convo, 180, "medium"), 15)
            except Exception:  # noqa: BLE001
                gist = ""
            gist = (gist or "").strip() or _lines([f"#{m['ch']} {m['name']}: {m['text'][:120]}" for m in chatter[-5:]])
            parts.append(f"**Team chat** ({len(chatter)} message{'s' if len(chatter) != 1 else ''})\n" + gist)
        return "Here's what you missed:\n\n" + "\n\n".join(parts)

    # questions about the company: answered from the handbook the owner wrote
    if "?" in t or re.match(r"^\s*(what|when|how|where|who|can|do|does|is|are)\b", t, re.I):
        if HANDBOOK_Q_RE.search(t):
            v = db.get_setting(CACHE, None) if not owner else view(db, OWNER)
            pages = (v or {}).get("handbook") or []
            page = best_page(pages, t)
            if page:
                try:
                    ans = await orch._wait_model(orch._small_model(
                        "Answer the question using ONLY this page from the company handbook. If the page doesn't answer it, "
                        "reply exactly NOT_FOUND. Keep it short.\n\n"
                        f"Page: {page['title']}\n{page['text'][:4000]}\n\nQuestion: {t}", 200, "medium"), 15)
                except Exception:  # noqa: BLE001
                    ans = ""
                ans = (ans or "").strip()
                if ans and "NOT_FOUND" not in ans:
                    return f"{ans}\n\n*From the company handbook: {page['title']}*"
                if not ans:  # the model isn't available: show the page itself rather than guess
                    body = page["text"].strip()
                    return (f"Here's what the company handbook says (**{page['title']}**):\n\n"
                            f"{body[:900]}{'…' if len(body) > 900 else ''}")
    return None


_WORD = re.compile(r"[a-z0-9]{3,}")
_STOP = {"what", "when", "how", "where", "who", "our", "the", "does", "can", "are", "for", "and", "with", "you", "company",
         "shop", "store", "have", "this", "that", "about", "is", "do", "we"}


def best_page(pages: list[dict], question: str) -> dict | None:
    def stems(text: str) -> set[str]:
        return {w.rstrip("s") for w in _WORD.findall(text.lower()) if w not in _STOP}

    q = stems(question)
    best, score = None, 0
    for p in pages:
        s = len(q & stems(p["title"] + " " + p["text"])) + 2 * len(q & stems(p["title"]))
        if s > score:
            best, score = p, s
    return best if score >= 2 and q else None


# ------------------------------------------------------------------------------------- the owner's phone (remote)
PIN_S = 600


def phone_pin(db) -> dict:
    """A 6-digit code the owner types on their phone to pair it (good for 10 minutes)."""
    s = _store(db)
    pin = f"{secrets.randbelow(10 ** 6):06d}"
    s["pin"] = {"h": hashlib.sha256(pin.encode()).hexdigest(), "until": time.time() + PIN_S}
    _save(db, s)
    return {"pin": pin, "url": f"http://{team.local_ip()}:{team.TEAM_PORT}/phone", "minutes": PIN_S // 60}


def phone_pair(db, ip: str, pin: str, label: str = "Phone") -> tuple[int, dict]:
    if team._too_many(ip):
        return 429, {"detail": "Too many wrong codes. Wait 10 minutes."}
    s = _store(db)
    p = s.get("pin") or {}
    ok = p and time.time() < p.get("until", 0) and hmac.compare_digest(
        hashlib.sha256(str(pin).strip().encode()).hexdigest(), p.get("h", ""))
    if not ok:
        team._fails.setdefault(ip, []).append(time.time())
        return 403, {"detail": "That code isn't right (or it's older than 10 minutes). Make a new one on your computer."}
    token = secrets.token_hex(32)
    s["phones"].append({"id": secrets.token_hex(4), "h": hashlib.sha256(token.encode()).hexdigest(),
                        "label": _clean(label, 40) or "Phone", "ts": time.time()})
    s.pop("pin", None)
    _save(db, s)
    return 200, {"token": token}


def phone_ok(db, auth: str) -> bool:
    token = (auth or "").removeprefix("Bearer ").strip()
    if not token or team.info(db).get("role") != "owner":
        return False
    h = hashlib.sha256(token.encode()).hexdigest()
    return any(hmac.compare_digest(h, p["h"]) for p in _store(db)["phones"])


def phone_forget(db) -> None:
    s = _store(db)
    s["phones"] = []
    _save(db, s)


def phone_view(db) -> dict:
    v = view(db, OWNER)
    tv = team.team_view(db)
    return {**v, "msgs": v["msgs"][-80:], "team": [{"name": p["name"], "status": p["status"], "status_words": p["status_words"],
                                                     "job_role": p["job_role"]} for p in tv["people"]],
            "journey": team.journey(db)}
