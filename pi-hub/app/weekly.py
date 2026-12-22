"""The owner's Monday report: what Roxxe did for the team last week, in money and hours, plus training and rules.

Counts only (never anyone's words), the same numbers as the Value report. Shown on the start screen once each week
from Monday morning; it can be saved as a page (print or PDF) and is never sent anywhere by itself.
"""

from __future__ import annotations

import datetime as dt
import html
from pathlib import Path

from . import team, workkit

SEEN = "weekly_report_seen"
FOLDER = Path.home() / "Documents" / "Roxxe" / "Reports"


def _week_key(day: dt.date | None = None) -> str:
    y, w, _ = (day or dt.date.today()).isocalendar()
    return f"{y}-W{w:02d}"


def report(db, numbers: dict | None = None) -> dict:
    from . import rulebook

    tv = team.team_view(db)
    people = tv.get("people") or []
    t = workkit.totals(db, people)
    wage = float(t["savings"]["wage"] or 0)
    mins = int(t.get("last_week_minutes") or 0)
    hours = round(mins / 60, 1)
    prev_week = int(t.get("week_minutes") or 0)  # so far this week (for a report opened later in the week)
    trained = []
    for p in people:
        if p.get("you"):
            continue
        tr = ((p.get("progress") or {}).get("training")) or {}
        if tr.get("total"):
            trained.append((p.get("name") or "Someone", tr.get("done", 0), tr["total"]))
    staff = [p for p in people if not p.get("you")]
    reminders = int(db.get_setting(rulebook.REMINDED, 0) or 0) + sum(((p.get("progress") or {}).get("reminders") or 0)
                                                                      for p in staff)
    today = dt.date.today()
    monday = today - dt.timedelta(days=today.weekday())
    last_mon = monday - dt.timedelta(days=7)
    return {"week": _week_key(), "from": last_mon.isoformat(), "to": (monday - dt.timedelta(days=1)).isoformat(),
            "company": tv.get("company_name") or "", "hours": hours, "money": round(hours * wage), "wage": wage,
            "this_week_hours": round(prev_week / 60, 1), "people": len(staff), "online": t.get("online", 0),
            "top": [(t["cat_names"].get(k, k), n) for k, n in t.get("top") or []][:4],
            "trained": trained, "trained_done": sum(1 for _, d, n in trained if d >= n),
            "reminders": reminders, "rules": len(rulebook.rules(db)), "numbers": numbers or {}}


def _money(v: float) -> str:
    return f"${v:,.0f}" if abs(v) >= 100 else f"${v:,.2f}"


def headline(r: dict) -> str:
    if r["hours"] >= 0.5:
        return f"Roxxe saved your team {r['hours']:g} hours last week (about {_money(r['money'])})."
    return "Your first Roxxe week is under way. Here's where things stand."


def lines(r: dict) -> list[str]:
    out = [headline(r)]
    if r["top"]:
        out.append("Most help with: " + ", ".join(f"{name.lower()} ({n})" for name, n in r["top"]) + ".")
    if r["people"]:
        out.append(f"{r['people']} {'person' if r['people'] == 1 else 'people'} on your team use Roxxe.")
    if r["trained"]:
        out.append(f"Training: {r['trained_done']} of {len(r['trained'])} finished. "
                   + "; ".join(f"{n} {d}/{t}" for n, d, t in r["trained"][:6]) + ".")
    if r["reminders"]:
        out.append(f"Roxxe gave {r['reminders']} gentle rule reminder{'' if r['reminders'] == 1 else 's'}.")
    n = r.get("numbers") or {}
    if n.get("square"):
        out.append(f"Square: {_money(n['square']['week'])} in sales this week ({n['square']['week_count']} payments).")
    if n.get("shopify"):
        sh = n["shopify"]
        out.append(f"Shopify: {sh['week_count']} orders this week ({_money(sh['week'])}), {sh['unshipped_count']} waiting to ship.")
    if n.get("quickbooks_month"):
        q = n["quickbooks_month"]
        out.append(f"QuickBooks this month: {_money(q['income'])} in, {_money(q['expenses'])} out.")
    if n.get("quickbooks_unpaid"):
        u = n["quickbooks_unpaid"]
        out.append(f"{len(u)} unpaid invoice{'' if len(u) == 1 else 's'} ({_money(sum(i['balance'] for i in u))}).")
    if not r["people"]:
        out.append("Next step: give your team their employee codes so their time saved shows up here too.")
    return out


def text(r: dict) -> str:
    title = f"{r['company'] or 'Your'} weekly Roxxe report"
    return title + "\n\n" + "\n".join("- " + ln for ln in lines(r))


def save_page(r: dict) -> str:
    e = html.escape
    items = "".join(f"<li>{e(ln)}</li>" for ln in lines(r)[1:])
    page = f"""<!DOCTYPE html><html><head><meta charset="utf-8"><title>Weekly report {e(r['week'])}</title><style>
body{{font:16px -apple-system,Helvetica,Arial,sans-serif;color:#1d1d1f;max-width:680px;margin:56px auto;padding:0 24px}}
h1{{font-size:28px;margin:0 0 4px}} .muted{{color:#6e6e73}} .big{{font-size:44px;font-weight:700;margin:28px 0 4px;letter-spacing:-.02em}}
li{{margin:10px 0;line-height:1.5}} @media print{{body{{margin:0}}}}</style></head><body>
<h1>{e(r['company'] or 'Your company')}</h1><div class=muted>Weekly Roxxe report \u00b7 {e(r['from'])} to {e(r['to'])}</div>
<div class=big>{r['hours']:g} hours saved</div><div class=muted>about {e(_money(r['money']))} at {e(_money(r['wage']))} an hour</div>
<ul>{items}</ul><p class=muted>Counts only: Roxxe never shares what anyone typed or said.</p></body></html>"""
    FOLDER.mkdir(parents=True, exist_ok=True)
    path = FOLDER / f"Roxxe weekly report {r['week']}.html"
    path.write_text(page, encoding="utf-8")
    return str(path)


def due(db, now: dt.datetime | None = None) -> bool:
    """Monday from 7am (or any later day that week) until the owner has seen it."""
    now = now or dt.datetime.now()
    if team.info(db).get("role") != "owner":
        return False
    if now.weekday() == 0 and now.hour < 7:
        return False
    return db.get_setting(SEEN, "") != _week_key(now.date())


def seen(db) -> None:
    db.set_setting(SEEN, _week_key())
