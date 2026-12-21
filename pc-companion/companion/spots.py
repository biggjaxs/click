"""Which question goes with which answer box. One box = one question, in the page's own words.

Takes the page's pieces in reading order (quiz._flatten: words and boxes, where each is, which paragraph and table cell
it's in) and gives every box its full question:
  "The general who lost was [  ] ."        -> "The general who lost was ____ ."   (a blank inside a sentence)
  "3x + 7 = 22" / "x = [  ]"               -> "3x + 7 = 22 x = ____"
  a table's row "Mars", column "Order"      -> "Planet: Mars. Order: ____"
  a question with a box under it            -> the question
Plain functions, no Mac calls, so they can be tested on their own."""
from __future__ import annotations

import re

BLANK = "____"
OTHER = "(blank)"  # another box in the same sentence
_NUMBERED = re.compile(r"^\s*(?:(?:q(?:uestion)?\s*)?\d{1,3}\s*[.):](?!\d)|\(?[a-h]\s*[.)]\s)", re.I)
_GENERIC = re.compile(r"^(?:\W*|(?:your\s+)?(?:answer|response)(?:\s+(?:here|text|box|field))?|(?:short|long)\s+answer(?:\s+text)?|"
                      r"type\s+(?:your\s+)?(?:answer\s+)?here.*|type\s+your\s+answer.*|enter\s+(?:your\s+|an?\s+)?(?:answer|text|"
                      r"response).*|rich\s+(?:text|content)\s+.*|text\s*(?:box|area|input|field)?|blank(?:\s*\d+)?|"
                      r"fill\s+in\s+the\s+blank.*|write\s+(?:your\s+)?(?:answer\s+)?here.*|answer\s*\d*|required.*|click\s+to\s+.*|"
                      r"input|textbox|start\s+typing.*|\d+)\W*$", re.I)
_ASK = re.compile(r"\?|_{3,}|:\s*$|=|^\s*\d{1,3}\s*[.)]|\b(?:explain|describe|why|how|what|which|who|whom|whose|when|where|"
                  r"compare|contrast|identify|list|name|define|summari[sz]e|calculate|solve|find|determine|evaluate|simplify|"
                  r"translate|write|give|state|convert|round|graph|complete|fill|choose|pick|discuss|predict|analy[sz]e)\b", re.I)

_ORDER = re.compile(r"^\W*(?:(?:directions?|instructions?)\b|(?:part|section)\s+\w+\s*[:.-]|(?:translate|solve|fill|write|conjugate|"
                    r"complete|use|choose|answer|simplify|round|convert|evaluate|find|match|change|correct|type|read)\b(?![^?]*\?))",
                    re.I)


def generic(label: str) -> bool:
    return bool(_GENERIC.match(label or ""))


def _right(i: dict) -> float:
    return float(i.get("x") or 0) + float(i.get("w") or 0)


def _same_line(a: dict, b: dict) -> bool:
    """b carries on right after a on the same line of the page."""
    if not all(k in i for i in (a, b) for k in ("x", "y", "w", "h")):
        return False
    mid_a, mid_b = a["y"] + a["h"] / 2, b["y"] + b["h"] / 2
    return abs(mid_a - mid_b) <= max(8.0, min(a["h"], b["h"]) * 0.6) and -6 <= b["x"] - _right(a) < 45


def _new_question(prev: dict, it: dict, has_box: bool) -> bool:
    """Both in one paragraph (a page written with line breaks): does this piece start the next question?"""
    if it["kind"] != "text":
        return False
    if _NUMBERED.match(it["text"]):
        return True
    # after a box, a new line starting with a capital is a new question; a small letter carries the sentence on
    return has_box and not _same_line(prev, it) and bool(re.match(r"\s*[A-Z¿¡\"“]", it["text"])) and \
        prev["kind"] == "field"


def paragraphs(flat: list[dict]) -> list[list[dict]]:
    """The pieces that belong together: the same paragraph, or side by side on one line."""
    out: list[list[dict]] = []
    for it in flat:
        if it["kind"] not in ("text", "field"):
            out.append([it])
            continue
        prev = out[-1][-1] if out else None
        if prev is not None and prev["kind"] in ("text", "field") and it.get("cell") == prev.get("cell"):
            together = (it.get("block") is not None and it.get("block") == prev.get("block")) or (
                _same_line(prev, it) and not (prev["kind"] == "field" and it["kind"] == "field"))
            if together and not _new_question(prev, it, any(p["kind"] == "field" for p in out[-1])):
                out[-1].append(it)
                continue
        out.append([it])
    return out


def _words(par: list[dict], box: dict | None = None) -> str:
    s = " ".join(p["text"] if p["kind"] == "text" else (BLANK if p is box else OTHER) for p in par)
    s = re.sub(r"\s+([.,;:!?])", r"\1", s)
    return re.sub(r"\s+", " ", s).strip()


def _weak(text: str) -> bool:
    """Too little to be a question by itself: "x =", "Answer:", "a.", ".", "*"."""
    t = re.sub(r"_{3,}|\(blank\)", " ", text or "")
    t = re.sub(r"^\s*(?:answers?|ans|response|solution|work|part\s+[a-z0-9])\b", " ", t, flags=re.I)
    if generic(t):
        return True
    if re.search(r"\?|[\dA-Za-z)]\s*[-+*/×÷^]\s*[\dA-Za-z(]|\d+\s*%|=\s*-?\d", t):
        return False
    return len(re.findall(r"[A-Za-z]{2,}", t)) < 2


def _tables(flat: list[dict]) -> dict:
    """{table: {(row, col): {"text", "box"}}} for the cells of the page's tables."""
    out: dict = {}
    for it in flat:
        c = it.get("cell")
        if c:
            cell = out.setdefault(c[0], {}).setdefault((c[1], c[2]), {"text": "", "box": False})
            if it["kind"] == "text":
                cell["text"] = (cell["text"] + " " + it["text"]).strip()
            else:
                cell["box"] = True
    return out


def _from_table(c: tuple, cells: dict) -> str:
    """A box in a table: its row's name and its column's heading."""
    _, r, col = c
    if any(v["box"] for (rr, _), v in cells.items() if rr == 0):
        head = {}  # the first row has boxes too: it isn't a heading
    else:
        head = {cc: v["text"] for (rr, cc), v in cells.items() if rr == 0}
    row = [(cc, v["text"]) for (rr, cc), v in sorted(cells.items()) if rr == r and cc != col and v["text"] and not v["box"]]
    if not row and not head.get(col):
        return ""
    if not head.get(col):  # "Capital of France | [   ]": the words next to it are the question
        left = [t for cc, t in row if cc < col] or [t for _, t in row]
        return left[-1] + (f" {BLANK}" if not re.search(r"[?:=]\s*$", left[-1]) else "")
    known = ". ".join(f"{head[cc]}: {t}" if head.get(cc) else t for cc, t in row)
    return (known + ". " if known else "") + (head[col] if head[col].endswith("?") else head[col].rstrip(": ") + ":") + f" {BLANK}"


def ask_each_box(flat: list[dict]) -> list[dict]:
    """Adds "q" (the box's question) to every field, and "used" to the words that are now part of one. Returns flat."""
    tables = _tables(flat)
    pars = paragraphs(flat)
    before: list[str] = []  # paragraphs since the last box, not used yet
    told_all = ""  # the last instructions: "Translate into Spanish:", "Solve each equation"
    last_q = ""
    for par in pars:
        boxes = [p for p in par if p["kind"] == "field"]
        if not boxes:
            if par[0]["kind"] == "text":
                before.append(_words(par))
            elif par[0]["kind"] != "end":
                before = []  # a choice: the words above belonged to it
            continue
        for b in before:
            if _ORDER.match(b) and len(b) < 220:
                told_all = b
        told = [b for b in before if not re.fullmatch(r"\W*", b) and not generic(b)]
        for box in boxes:
            own = _words(par, box)
            alone = _weak(own)
            cell = box.get("cell")
            q = ""
            if cell and alone:
                q = _from_table(cell, tables.get(cell[0], {}))
            if not q and not alone:
                q = own
                if len(boxes) == 1 and par[-1] is box and re.search(r"\?\s*" + BLANK + "$", q):
                    q = q[:-len(BLANK)].strip()  # "What is ...? [   ]" reads better without the blank
            if not q:
                label = re.sub(r"\s*\*?\s*\b(?:required(?:\s+question)?|your\s+answer)\b\s*", " ", box.get("label") or "",
                               flags=re.I).strip(" *")
                bit = own if re.search(r"[A-Za-z]\s*=|[A-Za-z]{2,}\s*:|^\W*\(?[a-h][.)]", own) and not generic(
                    own.replace(BLANK, "")) else ""  # keep the "x = ____"
                above = told[-1] if told else ""
                if told and len(told) > 1 and len(above) < 25 and not re.search(r"[?=\d]", above):
                    above = told[-2] + " " + above  # "Choose your words carefully." under the real question
                if label and not _weak(label) and _ASK.search(label):
                    q = label
                elif above:
                    q = f"{above} {bit}".strip()
                elif bit or (box is not boxes[0] or last_q):
                    q = f"{last_q} {bit}".strip()  # a second box for the same question
                elif label and not generic(label):
                    q = label
            box["q"] = re.sub(r"\s+", " ", re.sub(r"^\W*\*\s*|\s\*(?=\s|$)", " ", q)).strip()
            box["told"] = told_all if told_all and told_all not in box["q"] else ""
            last_q = box["q"].replace(BLANK, "").strip() or last_q
        for p in par:
            if p["kind"] == "text":
                p["used"] = True
        before = []
    return flat


def is_question(q: str) -> bool:
    """Something a person could answer ("What gas...?", "x + 3 = 9", "The capital is ____"), not a form's "First name"."""
    t = (q or "").strip()
    return bool(_ASK.search(t)) and (len(t.split()) >= 3 or bool(re.search(r"\d\s*[-+*/×÷^=]", t)))
