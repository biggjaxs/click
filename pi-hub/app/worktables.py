"""Questions that use a table on the worksheet ("Using the table to the right: how many volcanoes erupted since 1975?").

A small model is bad at counting and looking things up in a long list, so it never does that here:
  * a fill-in table row ("8 Krakatoa | Type of Volcano") is looked up in the worksheet's own table when it has one;
  * a counting / percent / "which is most common" question becomes a short form the model fills in (what to work out,
    which rows count) and the computer works it out, exact every time. Anything the table doesn't say ("is it in the
    Ring of Fire?") is a yes/no fact asked once for every row (where it is first, then yes/no), then counted;
  * a colouring task ("Stratovolcanoes = RED") becomes a list of which numbers get which colour.
"""
from __future__ import annotations

import difflib
import json
import re
from typing import Awaitable, Callable

_DATA_Q = re.compile(r"\b(?:how\s+many|#\s*of|number\s+of|total\b|percent(?:age)?|%|most\s+(?:common|commonly|often|"
                     r"frequent)|are\s+most|is\s+most|fewest|least\s+(?:common|commonly)|average|mean|count|oldest|"
                     r"newest|most\s+recent|earliest|latest|since\s+\d{3,4}|before\s+\d{3,4}|after\s+\d{3,4}|majority|"
                     r"the\s+(?:most|least|fewest|largest|smallest|highest|lowest|biggest|greatest|longest|shortest)|"
                     r"more\s+than\s+\d|less\s+than\s+\d|fewer\s+than\s+\d)", re.I)


def _num(cell: str):
    c = cell.replace(",", "")
    if re.fullmatch(r"-?\d{1,9}", c):
        return int(c)
    if re.fullmatch(r"-?\d*\.\d+", c):
        return float(c)
    return cell


def _key(head: str, used: set) -> str:
    k = re.sub(r"\s*\([^)]*\)", "", head).strip().lower()
    k = re.sub(r"[^a-z0-9]+", "_", k).strip("_") or "col"
    if k in ("", "no", "number", "num", "id") or head.strip() in ("#", "No.", "No"):
        k = "n"
    while k in used:
        k += "_2"
    used.add(k)
    return k


def tables_from(figures: list[dict] | None) -> list[dict]:
    """The companion's picture tables -> [{"rows": [{"n": 1, "planet": "Mercury", "type": "Rocky", "moons": 0}, ...]}].
    A heading row names the columns (else c1, c2...); a row's leading number is "n"; numbers become numbers."""
    out = []
    for f in figures or []:
        raw = [[" ".join(str(c).split()) for c in r] for r in (f.get("rows") or []) if isinstance(r, list) and len(r) >= 2]
        if len(raw) < 4:
            continue
        width = max(set(len(r) for r in raw), key=[len(r) for r in raw].count)  # the usual number of columns
        raw = [r for r in raw if len(r) == width]
        head = None
        if raw and not any(re.fullmatch(r"-?[\d.,]+", c) for c in raw[0]) and \
                sum(any(re.fullmatch(r"-?[\d.,]+", c) for c in r) for r in raw[1:]) >= len(raw[1:]) * 0.7:
            head, raw = raw[0], raw[1:]  # "# | Planet | Type | Moons": the columns' names
        used: set = set()
        keys = [_key(h, used) for h in head] if head else \
            ["n" if all(re.fullmatch(r"\d{1,3}", r[0]) for r in raw) and i == 0 else f"c{i}" for i in range(width)]
        rows = [{k: (_num(c) if c != "" else None) for k, c in zip(keys, r)} for r in raw]
        if len(rows) >= 4:
            out.append({"page": f.get("page"), "rows": rows, "head": head or []})
    return out


def is_data_question(text: str, tables: list[dict]) -> bool:
    return bool(tables) and bool(_DATA_Q.search(text or ""))


def _name(row: dict) -> str:
    return next((str(v) for k, v in row.items() if k != "n" and isinstance(v, str)), "")


def _norm(s: str) -> str:
    s = re.sub(r"\b(?:mt|mount|the|lake|cape)\b\.?", " ", (s or "").lower())
    return re.sub(r"[^a-z0-9]+", "", s)


def find_row(label: str, tables: list[dict]) -> dict | None:
    """'8 Krakatoa' -> the table's row 8 'Krakatau' (the same number and a close name, or a very close name)."""
    m = re.match(r"^\s*(\d{1,3})\s+(.*)$", label or "")
    num, name = (int(m.group(1)), m.group(2)) if m else (None, label or "")
    best, score = None, 0.0
    for t in tables:
        for r in t["rows"]:
            s = difflib.SequenceMatcher(None, _norm(name), _norm(_name(r))).ratio()
            if num is not None and r.get("n") == num:
                s += 0.35
            if s > score:
                best, score = r, s
    return best if score >= 0.85 else None


def choices_in(text: str) -> list[str]:
    """'Type of Volcano (Strato, Shield, Cinder)' -> ['Strato', 'Shield', 'Cinder']."""
    found = re.findall(r"\(([^()]{3,80},[^()]{2,80})\)", text or "")
    if not found:
        found = re.findall(r"(?:types?\s+of\s+\w+|choices?|options?)\s*:\s*([^.\n]{3,120})", text or "", re.I)
    if not found:
        return []
    return [c.strip(" .") for c in re.split(r",|\bor\b|/", re.sub(r"\band\b", ",", found[-1])) if c.strip(" .")][:8]


def match_choice(value: str, choices: list[str]) -> str | None:
    """'Stratovolcano' with choices ['Strato', 'Shield', 'Cinder'] -> 'Strato'."""
    v = (value or "").lower()
    for c in choices:
        w = c.lower().split()[0] if c.split() else ""
        if w and (w in v or v.split()[0] in c.lower() if v.split() else False):
            return c
    close = difflib.get_close_matches(v, [c.lower() for c in choices], n=1, cutoff=0.6)
    return next((c for c in choices if c.lower() == close[0]), None) if close else None


def row_answer(label: str, question: str, tables: list[dict]) -> str:
    """A fill-in table row answered from the worksheet's own table: the cell that is one of the column's choices."""
    row = find_row(label, tables)
    if not row:
        return ""
    choices = choices_in(question)
    for k, v in row.items():
        if k == "n" or not isinstance(v, str) or v == _name(row):
            continue
        if not choices or match_choice(v, choices):
            return v
    return ""


def colour_guide(question: str, parts: list[dict], tables: list[dict]) -> str:
    """'Composite / Stratovolcanoes = RED Highlight' ... -> 'RED: 1, 2, 4...; GREEN: 7, 9...'. The student colours."""
    legend = []
    for p in parts or []:
        m = re.search(r"(.+?)\s*=\s*([A-Za-z]{3,})\b", p.get("text") or "")
        if m:
            legend.append((m.group(1), m.group(2).upper()))
    if not legend or not tables:
        return ""
    out = []
    for words, colour in legend:
        w = words.lower()
        nums = [r["n"] for t in tables for r in t["rows"] if "n" in r and any(
            isinstance(v, str) and k != "n" and v != _name(r) and re.sub(r"s$", "", v.lower()) in w
            for k, v in r.items())]
        if nums:
            out.append(f"{colour} ({words.strip(' /')}): {', '.join(map(str, nums))}")
    return "; ".join(out)


# ---- questions worked out from the table --------------------------------------------------------------------------
PLAN_PROMPT = """A table on a student's worksheet. Its ONLY columns: {columns}
Rows: {sample}
(There are {count} rows.)

Question: {question}

Fill in how to work out the answer (the computer does the counting and the maths):
- "what": "count" (how many / # of), "percent" (what percentage), "most_common" (which value is most common),
  "majority" (are most of them ...? yes or no), "list" (which ones), "sum" / "average" / "max" / "min" (of a number
  column: the number itself), "which_max" / "which_min" (WHICH row has the most / least of a number column: its name).
- "rows": the conditions a row must meet to count (empty list = every row). Each condition is either
  {{"column": "<column>", "op": "==" or "!=" or ">=" or "<=" or ">" or "<", "value": <a value from that column>}}
  or {{"fact": "<a yes/no question about ONE row the table does not answer, e.g. Is it on the Pacific Ring of Fire?>", "want": true or false}}.
  If the question asks about something there is NO column for (rings, where it is, what it's made of...), you MUST use a
  "fact" condition for it: never count every row instead.
- "of": for percent, the conditions for the whole group it is a percentage OF (empty list = every row);
  for majority, same.
- "column": for most_common / sum / average / max / min / list / which_max / which_min, the (number) column to use.
Only use "percent" when the question asks for a percentage. Copy values exactly as they appear in the table.{facts}
Answer with JSON only."""

PLAN_SCHEMA = {"type": "object", "properties": {
    "what": {"type": "string", "enum": ["count", "percent", "most_common", "majority", "list", "sum", "average", "max", "min",
                                         "which_max", "which_min"]},
    "rows": {"type": "array", "items": {"type": "object", "properties": {
        "column": {"type": "string"}, "op": {"type": "string"}, "value": {}, "fact": {"type": "string"},
        "want": {"type": "boolean"}}}},
    "of": {"type": "array", "items": {"type": "object"}},
    "column": {"type": "string"}}, "required": ["what", "rows"]}

FACT_PROMPT = """Worksheet: {title}
For EACH item, first say where it is (country and region) or what it is, then answer true or false: {fact}
Items:
{items}
Answer with JSON only: {{"answers": [{{"n": 1, "where": "...", "yes": true}}, ...]}} (every item, in order)."""


CHECK_PROMPT = """Double-check each item: {fact}
Each one, with where it is:
{items}
Be strict: answer true only if you are sure. For each, say why in a few words, then true or false.
Answer with JSON only: {{"answers": [{{"n": 1, "why": "...", "yes": true}}, ...]}}"""


def fact_key(q: str) -> str:
    words = [w for w in re.findall(r"[a-z0-9]+", (q or "").lower()) if w not in
             {"is", "it", "this", "the", "a", "an", "located", "found", "on", "in", "of", "does", "do", "part", "within",
              "inside", "volcano", "row", "item", "lie", "lies", "sit", "sits", "there", "pacific"}]
    return " ".join(sorted(set(words)))


def _category(rows: list[dict], k: str) -> bool:
    """A column of a few repeated values (a type, a group), not each row's own name."""
    vals = [str(r.get(k)) for r in rows if isinstance(r.get(k), str)]
    uniq = set(vals)
    return bool(vals) and len(uniq) <= 8 and len(uniq) < len(vals) * 0.75


def describe_columns(rows: list[dict]) -> str:
    """'n (row number), c1 (names: Azul, Bezymianmy...), c2 (values: Stratovolcano, Cinder cone, Shield), c3 (numbers 1065-1995)'."""
    out = []
    for k in rows[0]:
        vals = [r.get(k) for r in rows if k in r]
        if k == "n":
            out.append("n (the row's number)")
        elif all(isinstance(v, (int, float)) for v in vals):
            out.append(f"{k} (numbers {min(vals)} to {max(vals)})")
        else:
            uniq = list(dict.fromkeys(str(v) for v in vals))
            out.append(f"{k} (one of: {', '.join(uniq)})" if _category(rows, k) else
                       f"{k} (each row's name, like {', '.join(uniq[:3])})")
    return "; ".join(out)


def _cell(row: dict, col: str):
    if col in row:
        return row[col]
    low = {k.lower(): k for k in row}
    return row.get(low.get(str(col).lower(), ""), None)


def _same(a, b) -> bool:
    if isinstance(a, (int, float)) and not isinstance(a, bool):
        try:
            return float(a) == float(b)
        except (TypeError, ValueError):
            return False
    return str(a).strip().lower() == str(b).strip().lower() or \
        difflib.SequenceMatcher(None, str(a).lower(), str(b).lower()).ratio() >= 0.85


def _meets(row: dict, cond: dict, facts: dict) -> bool:
    if cond.get("fact"):
        return facts.get(fact_key(cond["fact"]), {}).get(row.get("n"), False) == bool(cond.get("want", True))
    v, op, want = _cell(row, cond.get("column", "")), cond.get("op", "=="), cond.get("value")
    if v is None:
        return False
    if op in ("==", "="):
        return _same(v, want)
    if op == "!=":
        return not _same(v, want)
    try:
        a, b = float(v), float(want)
    except (TypeError, ValueError):
        return False
    return {">=": a >= b, "<=": a <= b, ">": a > b, "<": a < b}.get(op, False)


def work_out(plan: dict, rows: list[dict], facts: dict) -> object:
    """The model's form -> the answer, worked out by the computer."""
    pick = [r for r in rows if all(_meets(r, c, facts) for c in plan.get("rows") or [] if isinstance(c, dict))]
    what = plan.get("what")
    if what == "count":
        return len(pick)
    if what in ("percent", "majority"):
        base = [r for r in rows if all(_meets(r, c, facts) for c in plan.get("of") or [] if isinstance(c, dict))]
        if not base:
            return None
        inside = [r for r in pick if r in base]
        return round(100 * len(inside) / len(base), 1) if what == "percent" else len(inside) > len(base) / 2
    col = plan.get("column") or ""
    vals = [_cell(r, col) for r in pick if _cell(r, col) is not None]
    if what in ("which_max", "which_min"):  # "which planet has the most moons?" -> its name
        scored = [(_cell(r, col), r) for r in pick if isinstance(_cell(r, col), (int, float))]
        if not scored:
            return None
        best = (max if what == "which_max" else min)(scored, key=lambda x: x[0])[1]
        return _name(best) or None
    if what == "most_common":
        return max(set(map(str, vals)), key=[str(v) for v in vals].count) if vals else None
    if what == "list":
        return [str(v) for v in vals] or None
    nums = [float(v) for v in vals if isinstance(v, (int, float))]
    if not nums:
        return None
    return {"sum": sum(nums), "average": round(sum(nums) / len(nums), 1), "max": max(nums), "min": min(nums)}.get(what)


def _said(value: str, question: str) -> bool:
    """'Shield' in '# of shield volcanoes', 'Stratovolcano' in 'stratovolcanoes', 'Cinder cone' in 'cinder cone volcanoes'."""
    v = re.escape(value.lower()).replace(r"\ ", r"\s+")
    return bool(re.search(rf"\b{v}(?:e?s)?\b", question.lower()))


def complete(plan: dict, question: str, rows: list[dict], fact_words: list[str]) -> dict:
    """A small model sometimes forgets a condition the question states. Every table value the question names
    ("# of shield volcanoes") and every checked fact it mentions ("in the Ring of Fire") is a condition."""
    plan = {**plan, "rows": [c for c in plan.get("rows") or [] if isinstance(c, dict)]}
    q = question or ""
    # the question's own words say what to work out
    if re.search(r"\bhow\s+many\b|#\s*of\b|\bnumber\s+of\b", q, re.I) and plan.get("what") in ("list", "sum", "max", "min") \
            and not re.search(r"\b(?:total|altogether|combined|in\s+all)\b", q, re.I):
        plan["what"] = "count"
    if re.search(r"\bwhat\s+percent|\bpercentage\b", q, re.I) and plan.get("what") in ("count", "list"):
        plan["what"] = "percent"
    if re.search(r"^\W*(?:\(?[a-z]\)|[a-z]\.)?\s*(?:which|what|name)\b(?!\s+(?:is\s+the\s+)?(?:total|number|sum|average|"
                 r"percent))", q.split("?")[0].split(". ")[-1].strip(), re.I) and plan.get("what") in ("max", "min"):
        plan["what"] = "which_" + plan["what"]  # "which planet has the most moons?" -> the planet, not the number
    names = [k for k in rows[0] if k != "n" and not _category(rows, k) and any(isinstance(r.get(k), str) for r in rows)]
    plan["rows"] = [c for c in plan["rows"] if not (c.get("column") in names and c.get("op", "==") in ("==", "=") and
                                                     not _said(str(c.get("value", "")), q))]  # a name it made up
    for k in rows[0]:
        vals = list(dict.fromkeys(r.get(k) for r in rows if isinstance(r.get(k), str)))
        if k == "n" or not vals or not _category(rows, k):
            continue  # names (one per row) aren't categories
        said = [v for v in vals if _said(v, q)]
        has = any(c.get("column", "").lower() == k for c in plan["rows"])
        if len(said) == 1 and not has and plan.get("what") != "most_common":
            plan["rows"].append({"column": k, "op": "==", "value": said[0]})
    for w in fact_words:
        words = [x for x in fact_key(w).split() if len(x) > 2]
        if words and all(re.search(rf"\b{re.escape(x)}", q, re.I) for x in words) and \
                not any(fact_key(c.get("fact", "")) == fact_key(w) for c in plan["rows"]):
            outside = bool(re.search(r"\b(?:outside|not\s+in|NOT|aren'?t|are\s+not|is\s+not|isn'?t)\b", q))
            if plan.get("what") in ("percent", "majority") and not outside and re.search(r"\bmost\b|\bpercent", q, re.I):
                plan["rows"].append({"fact": w, "want": True})
            elif plan.get("what") not in ("percent", "majority") or outside:
                plan["rows"].append({"fact": w, "want": not outside})
    return plan


def facts_in(plan: dict) -> list[str]:
    return [c["fact"] for key in ("rows", "of") for c in (plan.get(key) or []) if isinstance(c, dict) and c.get("fact")]


def show(value: object, question: str) -> str:
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, float):
        value = int(value) if value.is_integer() else round(value, 1)
    if isinstance(value, (int, float)):
        return f"{value}%" if re.search(r"percent", question, re.I) and not re.search(r"_{3,}\s*%", question) else str(value)
    if isinstance(value, (list, tuple, set)):
        return ", ".join(str(v) for v in value)
    return str(value).strip()


Ask = Callable[[str, int, object], Awaitable[str]]


class TableAnswers:
    """Answers the table questions of one worksheet; facts asked about every row are remembered for the next questions."""

    def __init__(self, tables: list[dict], title: str, context: str, ask: Ask):
        self.tables, self.title, self.context, self.ask = tables, title, context, ask
        self.facts: dict[str, dict] = {}
        self.fact_words: list[str] = []

    @property
    def rows(self) -> list[dict]:
        return max(self.tables, key=lambda t: len(t["rows"]))["rows"] if self.tables else []

    async def _fact(self, q: str) -> None:
        key = fact_key(q)
        if key in self.facts:
            return
        items = "\n".join(f"{r.get('n', i + 1)}. " + ", ".join(str(v) for k, v in r.items() if k != "n")
                          for i, r in enumerate(self.rows))
        got: dict = {}
        try:
            raw = await self.ask(FACT_PROMPT.format(title=self.title[:120], fact=q, items=items),
                                 70 * len(self.rows) + 80, "json")
            where = {}
            for a in json.loads(raw).get("answers") or []:
                n = a.get("n")
                n = int(n) if isinstance(n, str) and n.strip().isdigit() else n
                got[n] = bool(a.get("yes"))
                where[n] = str(a.get("where") or "")
            yes = [r for r in self.rows if got.get(r.get("n"))]
            if yes:  # a second, strict look at the ones it said yes to (catches "Hawaii is in the Pacific, so yes")
                lst = "\n".join(f"{r.get('n')}. {_name(r)} - {where.get(r.get('n'), '')}" for r in yes)
                try:
                    again = json.loads(await self.ask(CHECK_PROMPT.format(fact=q, items=lst), 60 * len(yes) + 80, "json"))
                    sure = {(int(a["n"]) if str(a.get("n", "")).strip().isdigit() else a.get("n")): bool(a.get("yes"))
                            for a in again.get("answers") or [] if isinstance(a, dict)}
                    if len(sure) >= len(yes) * 0.8:  # only when it really looked at them all
                        for r in yes:
                            got[r.get("n")] = sure.get(r.get("n"), True)
                except Exception:  # noqa: BLE001
                    pass
        except Exception:  # noqa: BLE001
            got = {}
        if got:
            self.facts[key] = got
            self.fact_words.append(q)

    async def answer(self, question: str) -> str:
        """The exact answer worked out from the table, or '' (then the question is answered the normal way)."""
        rows = self.rows
        if not rows:
            return ""
        facts = ("\nYes/no facts already checked for every row (reuse these exact words): "
                 + "; ".join(f'"{w}"' for w in self.fact_words)) if self.fact_words else ""
        shown = rows if len(rows) <= 40 else rows[:3]  # all of a short table (so "than Earth" can use Earth's value)
        prompt = PLAN_PROMPT.format(columns=describe_columns(rows), sample=json.dumps(shown, ensure_ascii=False),
                                    count=len(rows), question=question[:500], facts=facts)
        for _ in range(2):
            try:
                plan = json.loads(await self.ask(prompt, 220, PLAN_SCHEMA))
            except Exception:  # noqa: BLE001
                continue
            if not isinstance(plan, dict):
                continue
            plan = complete(plan, question, rows, self.fact_words)
            for q in facts_in(plan):
                await self._fact(q)
            if any(fact_key(q) not in self.facts for q in facts_in(plan)):
                return ""  # the fact couldn't be checked: no guessing
            value = work_out(plan, rows, self.facts)
            if value is None or value == "" or value == []:
                continue
            return show(value, question)
        return ""
