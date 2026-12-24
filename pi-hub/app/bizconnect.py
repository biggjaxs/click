"""Business plugins: Microsoft 365 / Outlook (email and calendar), QuickBooks, Square, Shopify and Google reviews.

Sign-ins happen on the company's own page (Microsoft, Intuit, Google): Roxxe never sees a password. The keys it gets
back live only in the Mac's Keychain (connectors.secret_*). Nothing is sent, posted or charged by itself: email
replies are drafts, and a review reply is posted only when the person presses Post.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import logging
import os
import re
import secrets
import time
from urllib.parse import urlencode

import httpx

log = logging.getLogger("click.bizconnect")

# Roxxe's own Microsoft app (a public id, not a secret). Empty until it's registered: then each company can paste
# the id of an app they register themselves (Plugins shows the steps).
MS_CLIENT_ID = os.environ.get("ROXXE_MS_CLIENT_ID", "")
# Roxxe's own registration with Google, the same way: while it's empty the page shows the setup steps, and with it customers only
# press "Sign in with Google". (The secret of a desktop app is set when the installer is built, never written here.)
GOOGLE_CLIENT = (os.environ.get("ROXXE_GOOGLE_CLIENT_ID", ""), os.environ.get("ROXXE_GOOGLE_CLIENT_SECRET", ""))

OAUTH = {
    "microsoft": {
        "name": "Microsoft", "auth": "https://login.microsoftonline.com/common/oauth2/v2.0/authorize",
        "token": "https://login.microsoftonline.com/common/oauth2/v2.0/token", "public": True,
        "scope": "offline_access User.Read Mail.ReadWrite Calendars.Read", "uses": ("outlook", "outlook_cal"),
        "how": ["Go to entra.microsoft.com > App registrations > New registration. Name it Roxxe and choose "
                "\u201cAccounts in any organizational directory and personal Microsoft accounts\u201d.",
                "Under Redirect URI choose \u201cPublic client/native (mobile & desktop)\u201d and type http://localhost/oauth",
                "Press Register, copy the Application (client) ID and paste it here.",
                "Press Sign in with Microsoft. Microsoft's own page opens: sign in there (Roxxe never sees your password)."]},
    "quickbooks": {
        "name": "QuickBooks", "auth": "https://appcenter.intuit.com/connect/oauth2",
        "token": "https://oauth.platform.intuit.com/oauth2/v1/tokens/bearer", "public": False,
        "scope": "com.intuit.quickbooks.accounting", "uses": ("quickbooks",),
        "how": ["Go to developer.intuit.com, sign in, and create an app (QuickBooks Online and Payments > Accounting).",
                "Under Keys & credentials (Production), add the redirect URI shown below, then copy the Client ID "
                "and Client Secret and paste them here.",
                "Press Sign in with QuickBooks and choose your company on Intuit's own page."]},
}

CONNECTORS = {
    "outlook": {"name": "Outlook / Microsoft 365", "icon": "\U0001F4E7", "kind": "oauth", "provider": "microsoft",
                "what": "Read new email in Outlook or Microsoft 365 and save reply drafts there (nothing is sent by itself).",
                "try": ["check my email", "sort my inbox"]},
    "outlook_cal": {"name": "Outlook Calendar", "icon": "\U0001F4C6", "kind": "oauth", "provider": "microsoft",
                    "what": "Meeting times uses your Outlook calendar to find open times.",
                    "try": ["find a time to meet Maria"]},
    "quickbooks": {"name": "QuickBooks", "icon": "\U0001F4D2", "kind": "oauth", "provider": "quickbooks",
                   "what": "This month's money in and out, and invoices that are still unpaid.",
                   "try": ["how much did we make this month", "which invoices are unpaid"]},
    "square": {"name": "Square", "icon": "\U0001F7E9", "kind": "token", "field": "Square access token (starts with EAAA)",
               "what": "Sales today and this week from your Square payments.",
               "try": ["how were sales today"],
               "how": ["Go to developer.squareup.com/apps and sign in with your Square account.",
                       "Press + to create an app (name it Roxxe), open it, and choose Production at the top.",
                       "Copy the Production Access token and paste it here. Roxxe only reads payments."]},
    "shopify": {"name": "Shopify", "icon": "\U0001F6CD\uFE0F", "kind": "token",
                "field": "Your store address and Admin API token, e.g. mystore.myshopify.com shpat_...",
                "what": "Orders and sales this week, and orders still waiting to ship.",
                "try": ["how many orders this week", "which orders haven't shipped"],
                "how": ["In Shopify admin open Settings > Apps and sales channels > Develop apps > Create an app (Roxxe).",
                        "Under Configuration, give Admin API access to read_orders, then Install app.",
                        "Copy the Admin API access token (shpat_...) and paste it here after your store address."]},
    "greviews": {"name": "Google reviews", "icon": "\u2B50", "kind": "google",
                 "what": "Your newest Google reviews in Review replies, and post a reply when you press Post.",
                 "try": ["show my new google reviews"]},
}


# imported here, after CONNECTORS: connectors.py adds these to its own list when it loads, whichever loads first
from .connectors import ConnectError, secret_del, secret_get, secret_set  # noqa: E402


def _now() -> float:
    return time.time()


# ---------------------------------------------------------------------------------------------- sign-in (OAuth)
_PENDING: dict[str, dict] = {}
_TOKENS: dict[str, dict] = {}


def client(prov: str) -> tuple[str, str]:
    cid = secret_get(f"{prov}_client_id") or (MS_CLIENT_ID if prov == "microsoft" else "")
    return cid, secret_get(f"{prov}_client_secret")


def save_client(prov: str, client_id: str, client_secret: str = "") -> None:
    p = OAUTH.get(prov)
    if not p:
        raise ConnectError("No such sign-in.")
    client_id, client_secret = (client_id or "").strip(), (client_secret or "").strip()
    if not re.fullmatch(r"[\w-]{16,80}", client_id):
        raise ConnectError("That doesn't look like a Client ID.")
    if not p["public"] and len(client_secret) < 16:
        raise ConnectError("Paste the Client Secret too.")
    secret_set(f"{prov}_client_id", client_id)
    if client_secret:
        secret_set(f"{prov}_client_secret", client_secret)


def auth_url(prov: str, redirect: str) -> str:
    p = OAUTH.get(prov)
    if not p:
        raise ConnectError("No such sign-in.")
    cid, csec = client(prov)
    if not cid or (not p["public"] and not csec):
        raise ConnectError(f"Paste the {p['name']} Client ID first.")
    state, verifier = secrets.token_urlsafe(24), secrets.token_urlsafe(64)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    _PENDING[state] = {"prov": prov, "verifier": verifier, "redirect": redirect, "at": _now()}
    q = {"client_id": cid, "redirect_uri": redirect, "response_type": "code", "scope": p["scope"], "state": state}
    if p["public"]:
        q.update(code_challenge=challenge, code_challenge_method="S256", prompt="select_account")
    return p["auth"] + "?" + urlencode(q)


def provider_of(state: str) -> str:
    return (_PENDING.get(state or "") or {}).get("prov", "")


async def _token_call(prov: str, data: dict) -> dict:
    p = OAUTH[prov]
    cid, csec = client(prov)
    data = {**data, "client_id": cid}
    auth = None
    if not p["public"]:
        auth = (cid, csec)
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(p["token"], data=data, auth=auth, headers={"Accept": "application/json"})
    out = r.json() if r.content else {}
    if r.status_code != 200 or not out.get("access_token"):
        raise ConnectError(f"{p['name']} didn't finish the sign-in: "
                           + str(out.get("error_description") or out.get("error") or r.status_code)[:160])
    return out


async def finish(db, state: str, code: str, realm: str = "") -> str:
    from .connectors import set_on

    pend = _PENDING.pop(state or "", None)
    if not pend or _now() - pend["at"] > 900:
        raise ConnectError("That sign-in link expired. Press Sign in again.")
    prov, p = pend["prov"], OAUTH[pend["prov"]]
    data = {"grant_type": "authorization_code", "code": code, "redirect_uri": pend["redirect"]}
    if p["public"]:
        data["code_verifier"] = pend["verifier"]
    out = await _token_call(prov, data)
    if out.get("refresh_token"):
        secret_set(f"{prov}_refresh", out["refresh_token"])
    _TOKENS[prov] = {"value": out["access_token"], "until": _now() + int(out.get("expires_in", 3000)) - 60}
    if prov == "quickbooks" and realm:
        db.set_setting("quickbooks_realm", re.sub(r"\D", "", realm)[:30])
    for cid in p["uses"]:
        set_on(db, cid, True)
    who = p["name"]
    if prov == "microsoft":
        try:
            me = await ms_get("/me")
            who = me.get("mail") or me.get("userPrincipalName") or who
            db.set_setting("microsoft_account", who)
        except Exception:  # noqa: BLE001
            pass
    return who


def disconnect(db, prov: str) -> None:
    from .connectors import set_on

    secret_del(f"{prov}_refresh")
    _TOKENS.pop(prov, None)
    for cid in OAUTH[prov]["uses"]:
        set_on(db, cid, False)
    if prov == "microsoft":
        db.set_setting("microsoft_account", "")


async def _token(prov: str) -> str:
    t = _TOKENS.get(prov) or {}
    if t.get("value") and t.get("until", 0) > _now():
        return t["value"]
    refresh = secret_get(f"{prov}_refresh")
    if not refresh:
        raise ConnectError(f"{OAUTH[prov]['name']} isn't connected yet. Open Connected apps and sign in.")
    data = {"grant_type": "refresh_token", "refresh_token": refresh}
    if prov == "microsoft":
        data["scope"] = OAUTH[prov]["scope"]
    out = await _token_call(prov, data)
    if out.get("refresh_token"):
        secret_set(f"{prov}_refresh", out["refresh_token"])
    _TOKENS[prov] = {"value": out["access_token"], "until": _now() + int(out.get("expires_in", 3000)) - 60}
    return _TOKENS[prov]["value"]


def connected(prov: str) -> bool:
    return bool(secret_get(f"{prov}_refresh"))


# ---------------------------------------------------------------------------------------------- Microsoft 365
GRAPH = "https://graph.microsoft.com/v1.0"


async def ms_get(path: str, params: dict | None = None) -> dict:
    tok = await _token("microsoft")
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.get(GRAPH + path, params=params, headers={"Authorization": f"Bearer {tok}"})
    if r.status_code >= 400:
        raise ConnectError(f"Microsoft said no ({r.status_code}).")
    return r.json()


async def ms_post(path: str, body: dict) -> dict:
    tok = await _token("microsoft")
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.post(GRAPH + path, json=body, headers={"Authorization": f"Bearer {tok}"})
    if r.status_code >= 400:
        raise ConnectError(f"Microsoft said no ({r.status_code}).")
    return r.json() if r.content else {}


def _ms_mail(m: dict) -> dict:
    frm = (m.get("from") or {}).get("emailAddress") or {}
    return {"id": m.get("id", ""), "from": f"{frm.get('name', '')} <{frm.get('address', '')}>".strip(),
            "subject": m.get("subject") or "", "date": m.get("receivedDateTime") or "",
            "snippet": re.sub(r"\s+", " ", m.get("bodyPreview") or "")[:300], "reply_to": frm.get("address", "")}


async def outlook_list(n: int = 15) -> list[dict]:
    got = await ms_get("/me/mailFolders/inbox/messages", {"$top": str(n), "$orderby": "receivedDateTime desc",
                                                          "$select": "id,from,subject,receivedDateTime,bodyPreview"})
    return [_ms_mail(m) for m in got.get("value", [])]


async def outlook_draft(to: str, subject: str, body: str) -> str:
    m = re.search(r"<([^>]+)>", to or "")
    addr = (m.group(1) if m else to or "").strip()
    got = await ms_post("/me/messages", {"subject": subject[:250], "body": {"contentType": "Text", "content": body[:20000]},
                                         "toRecipients": [{"emailAddress": {"address": addr}}] if addr else []})
    return got.get("id", "")


async def outlook_events(day: dt.date, days: int = 1) -> list[dict]:
    start = dt.datetime.combine(day, dt.time.min)
    end = start + dt.timedelta(days=days)
    got = await ms_get("/me/calendarView", {"startDateTime": start.isoformat(), "endDateTime": end.isoformat(),
                                            "$select": "subject,start,end,isAllDay", "$top": "100"})
    out = []
    for e in got.get("value", []):
        out.append({"title": e.get("subject") or "", "start": ((e.get("start") or {}).get("dateTime") or "")[:19],
                    "end": ((e.get("end") or {}).get("dateTime") or "")[:19], "all_day": bool(e.get("isAllDay"))})
    return out


# ---------------------------------------------------------------------------------------------- QuickBooks
def _qb_base(db) -> str:
    realm = db.get_setting("quickbooks_realm", "") or ""
    if not realm:
        raise ConnectError("QuickBooks isn't connected yet. Open Connected apps and sign in.")
    host = "sandbox-quickbooks.api.intuit.com" if db.get_setting("quickbooks_sandbox", False) else "quickbooks.api.intuit.com"
    return f"https://{host}/v3/company/{realm}"


async def qb_get(db, path: str, params: dict | None = None) -> dict:
    tok = await _token("quickbooks")
    async with httpx.AsyncClient(timeout=25) as c:
        r = await c.get(_qb_base(db) + path, params={**(params or {}), "minorversion": "73"},
                        headers={"Authorization": f"Bearer {tok}", "Accept": "application/json"})
    if r.status_code >= 400:
        raise ConnectError(f"QuickBooks said no ({r.status_code}).")
    return r.json()


def _pl_totals(report: dict) -> dict:
    """Income, expenses and net from a QuickBooks Profit and Loss report."""
    out = {"income": 0.0, "expenses": 0.0, "net": 0.0}

    def walk(rows):
        for row in rows or []:
            grp = (row.get("group") or "").lower()
            summ = (row.get("Summary") or {}).get("ColData") or []
            if summ and grp in ("income", "expenses", "netincome"):
                try:
                    v = float(summ[-1].get("value") or 0)
                except ValueError:
                    v = 0.0
                out[{"income": "income", "expenses": "expenses", "netincome": "net"}[grp]] = v
            walk((row.get("Rows") or {}).get("Row"))
    walk(((report or {}).get("Rows") or {}).get("Row"))
    return out


async def qb_month(db) -> dict:
    today = dt.date.today()
    rep = await qb_get(db, "/reports/ProfitAndLoss", {"start_date": today.replace(day=1).isoformat(),
                                                        "end_date": today.isoformat()})
    return _pl_totals(rep)


async def qb_unpaid(db) -> list[dict]:
    got = await qb_get(db, "/query", {"query": "select * from Invoice where Balance > '0' maxresults 25"})
    out = []
    for inv in (got.get("QueryResponse") or {}).get("Invoice", []):
        out.append({"number": inv.get("DocNumber") or "", "customer": (inv.get("CustomerRef") or {}).get("name", ""),
                    "due": inv.get("DueDate") or "", "balance": float(inv.get("Balance") or 0)})
    out.sort(key=lambda x: x["due"])
    return out


# ---------------------------------------------------------------------------------------------- Square and Shopify
def check_token(cid: str, value: str) -> str:
    v = (value or "").strip()
    if cid == "square" and not re.fullmatch(r"EAAA[\w-]{40,}", v):
        raise ConnectError("That doesn't look like a Square access token (it starts with EAAA).")
    if cid == "shopify":
        m = re.fullmatch(r"(?:https?://)?([a-z0-9-]+\.myshopify\.com)/?\s+(shpat_[a-f0-9]{20,})", v, re.I)
        if not m:
            raise ConnectError("Type your store address, a space, then the token: mystore.myshopify.com shpat_...")
        v = f"{m.group(1).lower()} {m.group(2)}"
    return v


def _week_start(today: dt.date | None = None) -> dt.date:
    today = today or dt.date.today()
    return today - dt.timedelta(days=today.weekday())


async def square_sales() -> dict:
    tok = secret_get("square")
    if not tok:
        raise ConnectError("Square isn't connected yet.")
    begin = dt.datetime.combine(_week_start(), dt.time.min).astimezone().isoformat()
    total = today_total = 0
    n = n_today = 0
    cursor = ""
    today = dt.date.today().isoformat()
    async with httpx.AsyncClient(timeout=25) as c:
        for _ in range(10):
            params = {"begin_time": begin, "limit": "100", **({"cursor": cursor} if cursor else {})}
            r = await c.get("https://connect.squareup.com/v2/payments", params=params,
                            headers={"Authorization": f"Bearer {tok}", "Square-Version": "2024-10-17"})
            if r.status_code >= 400:
                raise ConnectError(f"Square said no ({r.status_code}).")
            d = r.json()
            for p in d.get("payments", []):
                if p.get("status") != "COMPLETED":
                    continue
                amt = int((p.get("amount_money") or {}).get("amount") or 0) - int((p.get("refunded_money") or {}).get("amount") or 0)
                total += amt
                n += 1
                if str(p.get("created_at", "")).startswith(today):
                    today_total += amt
                    n_today += 1
            cursor = d.get("cursor") or ""
            if not cursor:
                break
    return {"week": total / 100, "week_count": n, "today": today_total / 100, "today_count": n_today}


async def shopify_orders() -> dict:
    raw = secret_get("shopify")
    if not raw or " " not in raw:
        raise ConnectError("Shopify isn't connected yet.")
    shop, tok = raw.split(" ", 1)
    since = dt.datetime.combine(_week_start(), dt.time.min).astimezone().isoformat()
    async with httpx.AsyncClient(timeout=25) as c:
        r = await c.get(f"https://{shop}/admin/api/2024-10/orders.json",
                        params={"status": "any", "created_at_min": since, "limit": "250",
                                "fields": "name,total_price,financial_status,fulfillment_status,created_at,cancelled_at"},
                        headers={"X-Shopify-Access-Token": tok})
    if r.status_code >= 400:
        raise ConnectError(f"Shopify said no ({r.status_code}).")
    orders = [o for o in r.json().get("orders", []) if not o.get("cancelled_at")]
    waiting = [o["name"] for o in orders if not o.get("fulfillment_status") and o.get("financial_status") == "paid"]
    return {"week": round(sum(float(o.get("total_price") or 0) for o in orders), 2), "week_count": len(orders),
            "unshipped": waiting[:20], "unshipped_count": len(waiting)}


# ---------------------------------------------------------------------------------------------- Google reviews
REVIEWS_SCOPE = "https://www.googleapis.com/auth/business.manage"
_STARS = {"ONE": 1, "TWO": 2, "THREE": 3, "FOUR": 4, "FIVE": 5}


async def google_reviews(db, n: int = 10) -> list[dict]:
    from .connectors import google_get

    try:
        accts = (await google_get("https://mybusinessaccountmanagement.googleapis.com/v1/accounts")).get("accounts", [])
    except ConnectError as exc:
        raise ConnectError("Google reviews need Google's OK for your Google project (Business Profile API), and "
                           "signing in with Google again with reviews switched on.") from exc
    out = []
    for a in accts[:3]:
        locs = (await google_get(f"https://mybusinessbusinessinformation.googleapis.com/v1/{a['name']}/locations",
                                 {"readMask": "name,title"})).get("locations", [])
        for loc in locs[:5]:
            got = await google_get(f"https://mybusiness.googleapis.com/v4/{a['name']}/{loc['name']}/reviews",
                                   {"pageSize": n})
            for r in got.get("reviews", []):
                out.append({"id": r.get("name", ""), "place": loc.get("title", ""),
                            "who": (r.get("reviewer") or {}).get("displayName", "A customer"),
                            "stars": _STARS.get(r.get("starRating", ""), 0), "text": r.get("comment", ""),
                            "date": r.get("createTime", ""), "replied": bool(r.get("reviewReply"))})
    out.sort(key=lambda r: r["date"], reverse=True)
    return out[:n]


async def google_review_reply(review_id: str, text: str) -> None:
    """Post a public reply. Only called when the person presses Post for that one review."""
    from .connectors import _google_token

    if not re.fullmatch(r"accounts/\d+/locations/\d+/reviews/[\w-]+", review_id or ""):
        raise ConnectError("That review can't be found.")
    tok = await _google_token()
    async with httpx.AsyncClient(timeout=20) as c:
        r = await c.put(f"https://mybusiness.googleapis.com/v4/{review_id}/reply", json={"comment": text[:4000]},
                        headers={"Authorization": f"Bearer {tok}"})
    if r.status_code >= 400:
        raise ConnectError(f"Google said no ({r.status_code}).")


# ---------------------------------------------------------------------------------------------- one summary
async def business_numbers(db) -> dict:
    """Everything connected, in one place (each part may be missing)."""
    from .connectors import is_on

    out: dict = {"parts": [], "errors": {}}
    jobs = []
    if is_on(db, "square"):
        jobs.append(("square", square_sales()))
    if is_on(db, "shopify"):
        jobs.append(("shopify", shopify_orders()))
    if is_on(db, "quickbooks"):
        jobs.append(("quickbooks_month", qb_month(db)))
        jobs.append(("quickbooks_unpaid", qb_unpaid(db)))
    import asyncio

    res = await asyncio.gather(*(j for _, j in jobs), return_exceptions=True)
    for (name, _), r in zip(jobs, res):
        if isinstance(r, Exception):
            out["errors"][name] = str(r)[:200]
        else:
            out[name] = r
            out["parts"].append(name)
    return out
