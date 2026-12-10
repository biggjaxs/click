"""Roxxe makes videos from code: a short script (scenes) becomes an animated MP4, all on this Mac.

Every frame is drawn here (Qt's painter): a flowing colour background with soft light, titles that rise in word by
word, points that slide in one after another on a glass card, big numbers that count up, quotes, and an end card,
with smooth fades between scenes and a thin progress bar. Apple's own video writer (the small `roxxe-video` helper,
hardware H.264) turns the frames into the MP4. With a voice-over, each scene is spoken with the Mac's own voice
(`say`) and lasts as long as its words.

The script looks like:
{"title": "...", "color": "#6d5dfc", "voice": true,
 "scenes": [{"kind": "title"|"points"|"big"|"quote"|"end", "heading": "...", "text": "...", "points": [...],
             "say": "what the voice says"}]}
"""
from __future__ import annotations

import logging
import math
import os
import re
import subprocess
import sys
import tempfile
import time
import wave
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (QColor, QFont, QFontMetricsF, QImage, QLinearGradient, QPainter, QPainterPath, QPen,
                           QRadialGradient)

log = logging.getLogger("click.video")

W, H, FPS = 1280, 720, 30
FADE = 0.45                    # seconds each scene fades in and out
KINDS = ("title", "points", "big", "quote", "end")
FONT = "Helvetica Neue"


# ---- the helper that writes the MP4 ----------------------------------------------------------------------------------
def helper_path() -> Path | None:
    cands = []
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
        cands += [base / "bin" / "roxxe-video", Path(sys.executable).parent.parent / "Resources" / "bin" / "roxxe-video"]
    here = Path(__file__).resolve().parents[2] / "packaging" / "bin" / "roxxe-video"  # while developing
    cands += [here] + [Path(p) / "roxxe-video" for p in os.environ.get("PATH", "").split(os.pathsep) if p]
    return next((c for c in cands if c.exists() and os.access(c, os.X_OK)), None)


# ---- cleaning the script ---------------------------------------------------------------------------------------------
def clean(story: dict) -> dict:
    """A tidy, safe script: known scene kinds, short text, 2-9 scenes, a title card first and an end card last."""
    def txt(v, n=140):
        return re.sub(r"\s+", " ", str(v or "")).strip()[:n]

    title = txt(story.get("title"), 70) or "My video"
    color = str(story.get("color") or "")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        color = "#6d5dfc"
    scenes = []
    for sc in (story.get("scenes") or [])[:10]:
        if not isinstance(sc, dict):
            continue
        kind = sc.get("kind") if sc.get("kind") in KINDS else "points" if sc.get("points") else "title"
        s = {"kind": kind, "heading": txt(sc.get("heading"), 70), "text": txt(sc.get("text"), 160),
             "points": [txt(p, 70) for p in (sc.get("points") or []) if txt(p)][:5], "say": txt(sc.get("say"), 400)}
        if kind == "points" and not s["points"]:
            s["kind"] = "title"
        if not (s["heading"] or s["text"] or s["points"]):
            continue
        scenes.append(s)
    if not scenes or scenes[0]["kind"] != "title":
        scenes.insert(0, {"kind": "title", "heading": title, "text": "", "points": [], "say": title})
    if scenes[-1]["kind"] != "end":
        scenes.append({"kind": "end", "heading": "Thanks for watching", "text": title, "points": [], "say": ""})
    return {"title": title, "color": color, "voice": bool(story.get("voice", True)), "scenes": scenes[:10]}


def scene_seconds(sc: dict, spoken: float = 0.0) -> float:
    """How long a scene stays: long enough to read (and to hear its words)."""
    words = len((sc["heading"] + " " + sc["text"] + " " + " ".join(sc["points"])).split())
    base = {"title": 3.2, "points": 2.4 + 1.1 * len(sc["points"]), "big": 3.6, "quote": 4.0, "end": 3.0}[sc["kind"]]
    return round(max(base, 1.6 + words * 0.28, spoken + 0.9), 2)


# ---- the voice-over ------------------------------------------------------------------------------------------------
def _say(text: str, out: Path, voice: str = "") -> float:
    cmd = ["say", "-o", str(out), "--data-format=LEI16@22050"] + (["-v", voice] if voice else []) + [text]
    subprocess.run(cmd, capture_output=True, timeout=120)
    with wave.open(str(out)) as w:
        return w.getnframes() / w.getframerate()


def voice_over(scenes: list[dict], lengths: list[float], clips: list[Path | None], out: Path) -> Path | None:
    """One sound track: each scene's words at the start of its scene, silence for the rest."""
    rate, frames = 22050, bytearray()
    for sc_len, clip in zip(lengths, clips):
        want = int(sc_len * rate) * 2
        part = b""
        if clip and clip.exists():
            with wave.open(str(clip)) as w:
                part = w.readframes(w.getnframes())[:want]
        lead = int(0.25 * rate) * 2 if part else 0  # a breath after the fade-in
        frames += b"\0" * lead + part[: max(0, want - lead)] + b"\0" * max(0, want - lead - len(part))
    wav = out.with_suffix(".wav")
    with wave.open(str(wav), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(bytes(frames))
    m4a = out.with_suffix(".m4a")
    subprocess.run(["afconvert", "-f", "m4af", "-d", "aac", str(wav), str(m4a)], capture_output=True, timeout=120)
    return m4a if m4a.exists() else None


# ---- motion helpers --------------------------------------------------------------------------------------------------
def ease(x: float) -> float:  # ease-out cubic
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def back(x: float) -> float:  # a soft pop
    x = max(0.0, min(1.0, x))
    c = 1.5
    return 1 + (c + 1) * (x - 1) ** 3 + c * (x - 1) ** 2


def _font(px: float, weight=QFont.Bold, italic=False) -> QFont:
    f = QFont(FONT)
    f.setPixelSize(max(8, int(px)))
    f.setWeight(weight)
    f.setItalic(italic)
    return f


def _wrap(text: str, font: QFont, width: float) -> list[str]:
    fm, lines, line = QFontMetricsF(font), [], ""
    for word in text.split():
        trial = (line + " " + word).strip()
        if fm.horizontalAdvance(trial) <= width or not line:
            line = trial
        else:
            lines.append(line)
            line = word
    return lines + ([line] if line else [])


def _fit(text: str, px: float, width: float, max_lines: int, weight=QFont.Bold) -> tuple[QFont, list[str]]:
    while px > 18:
        f = _font(px, weight)
        lines = _wrap(text, f, width)
        if len(lines) <= max_lines:
            return f, lines
        px *= 0.9
    f = _font(18, weight)
    return f, _wrap(text, f, width)[:max_lines]


# ---- drawing ---------------------------------------------------------------------------------------------------------
def safe_hue(h: float) -> float:
    """Any hue, moved out of the yellow band (yellow turns muddy olive when it's darkened)."""
    h %= 1.0
    if 0.1 < h < 0.17:
        return 0.08
    if 0.17 <= h < 0.26:
        return 0.32
    return h


class Painter:
    def __init__(self, story: dict):
        self.story = story
        self.accent = QColor(story["color"])
        h, s, v, _ = self.accent.getHsvF()
        h = safe_hue(max(0.0, h))  # yellows go muddy olive when darkened: amber or a clean green instead
        s = max(s, 0.65)       # pale colours look washed out: keep them rich
        self.accent = QColor.fromHsvF(h, s, max(v, 0.85))
        self.deep = QColor.fromHsvF(safe_hue(h), min(1, s * 0.85), 0.26)
        self.mid = QColor.fromHsvF(safe_hue(h + 0.06), min(1, s * 0.9), 0.55)
        self.cool = QColor.fromHsvF(safe_hue(h - 0.08), 0.75, 0.9)   # a neighbouring colour, never muddy

    def background(self, p: QPainter, t: float) -> None:
        g = QLinearGradient(0, 0, W, H)
        g.setColorAt(0, self.deep)
        g.setColorAt(1, self.mid.darker(130))
        p.fillRect(0, 0, W, H, g)
        for i, (col, r) in enumerate(((self.accent, 520), (self.cool, 460), (self.mid.lighter(150), 400))):
            x = W * (0.5 + 0.38 * math.sin(t * 0.21 + i * 2.1))
            y = H * (0.5 + 0.34 * math.cos(t * 0.17 + i * 1.7))
            rg = QRadialGradient(QPointF(x, y), r)
            c0 = QColor(col)
            c0.setAlphaF(0.55)
            c1 = QColor(col)
            c1.setAlphaF(0.0)
            rg.setColorAt(0, c0)
            rg.setColorAt(1, c1)
            p.fillRect(0, 0, W, H, rg)
        vg = QRadialGradient(QPointF(W / 2, H / 2), W * 0.75)  # soft darker edges
        vg.setColorAt(0.55, QColor(0, 0, 0, 0))
        vg.setColorAt(1, QColor(0, 0, 0, 80))
        p.fillRect(0, 0, W, H, vg)

    def _text(self, p: QPainter, lines, font, y, alpha=1.0, color=QColor("white"), center=True, x=None, stagger_t=None):
        fm = QFontMetricsF(font)
        p.setFont(font)
        lh = fm.height() * 1.08
        for i, line in enumerate(lines):
            k = 1.0 if stagger_t is None else ease((stagger_t - i * 0.12) / 0.55)
            c = QColor(color)
            c.setAlphaF(max(0.0, min(1.0, alpha * k)))
            p.setPen(c)
            w = fm.horizontalAdvance(line)
            lx = (W - w) / 2 if center else x
            p.drawText(QPointF(lx, y + i * lh + (1 - k) * 26 + fm.ascent()), line)
        return lh * len(lines)

    def _glass(self, p: QPainter, rect: QRectF, alpha: float):
        path = QPainterPath()
        path.addRoundedRect(rect, 28, 28)
        p.fillPath(path, QColor(255, 255, 255, int(26 * alpha)))
        p.setPen(QPen(QColor(255, 255, 255, int(60 * alpha)), 1.2))
        p.drawPath(path)

    def scene(self, p: QPainter, sc: dict, lt: float, dur: float) -> None:
        a = min(ease(lt / FADE), ease((dur - lt) / FADE))  # fade in and out
        p.save()
        p.translate(0, (1 - ease(lt / 0.8)) * 14)
        kind = sc["kind"]
        if kind in ("title", "end"):
            f, lines = _fit(sc["heading"], 84 if kind == "title" else 70, W * 0.8, 3)
            fm = QFontMetricsF(f)
            block = fm.height() * 1.08 * len(lines)
            sub_f = _font(30, QFont.Normal)
            sub = _wrap(sc["text"], sub_f, W * 0.7)[:2] if sc["text"] else []
            total = block + (QFontMetricsF(sub_f).height() * 1.2 * len(sub) + 26 if sub else 0)
            y = (H - total) / 2
            bar_w = 90 * ease((lt - 0.2) / 0.7)
            p.fillRect(QRectF((W - bar_w) / 2, y - 34, bar_w, 6), self.accent.lighter(140))
            self._text(p, lines, f, y, a, stagger_t=lt)
            if sub:
                self._text(p, sub, sub_f, y + block + 26, a * ease((lt - 0.45) / 0.6), QColor(255, 255, 255, 205))
            if kind == "end":
                small = _font(22, QFont.Normal)
                self._text(p, ["Made with Roxxe"], small, H - 92, a * 0.7, QColor(255, 255, 255, 170))
        elif kind == "points":
            hf, hl = _fit(sc["heading"] or self.story["title"], 54, W * 0.82, 2)
            pts = sc["points"]
            pf = _font(36 if len(pts) <= 3 else 31, QFont.DemiBold)
            fm = QFontMetricsF(pf)
            rows = [_wrap(t, pf, W * 0.66)[:2] for t in pts]
            row_h = [fm.height() * 1.12 * len(r) + 30 for r in rows]
            block = QFontMetricsF(hf).height() * 1.08 * len(hl) + 30 + sum(row_h) + 40
            y = max(48, (H - block) / 2)  # the heading and the card sit in the middle
            y += self._text(p, hl, hf, y, a, stagger_t=lt) + 30
            card = QRectF(W * 0.12, y, W * 0.76, sum(row_h) + 34)
            self._glass(p, card, a * ease((lt - 0.2) / 0.5))
            per = max(0.55, (dur - 1.4) / max(1, len(pts)))  # each point arrives in turn
            ry = y + 22
            for i, (r, rh) in enumerate(zip(rows, row_h)):
                k = ease((lt - 0.5 - i * per) / 0.5)
                if k <= 0:
                    ry += rh
                    continue
                dot = QColor(self.accent.lighter(150))
                dot.setAlphaF(a * k)
                p.setPen(Qt.NoPen)
                p.setBrush(dot)
                p.drawEllipse(QPointF(card.left() + 44 - (1 - k) * 30, ry + fm.ascent() * 0.62), 8 * back(k), 8 * back(k))
                self._text(p, r, pf, ry, a * k, center=False, x=card.left() + 74 - (1 - k) * 40)
                ry += rh
        elif kind == "big":
            big = sc["heading"]
            m = re.fullmatch(r"([^\d]*)([\d,]+(?:\.\d+)?)(.*)", big)
            if m:  # numbers count up
                raw = m.group(2).replace(",", "")
                val = float(raw) * ease((lt - 0.2) / 1.4)
                shown = f"{val:,.{len(raw.split('.')[1]) if '.' in raw else 0}f}"
                big = m.group(1) + shown + m.group(3)
            f, lines = _fit(big, 150, W * 0.85, 2)
            s = back((lt - 0.05) / 0.6)
            p.save()
            p.translate(W / 2, H * 0.42)
            p.scale(0.6 + 0.4 * s, 0.6 + 0.4 * s)
            p.translate(-W / 2, -H * 0.42)
            fm = QFontMetricsF(f)
            self._text(p, lines, f, H * 0.42 - fm.height() * 1.08 * len(lines) / 2, a, self.accent.lighter(175))
            p.restore()
            if sc["text"]:
                sf = _font(34, QFont.Normal)
                self._text(p, _wrap(sc["text"], sf, W * 0.7)[:3], sf, H * 0.62, a * ease((lt - 0.6) / 0.6))
        elif kind == "quote":
            qf = _font(200, QFont.Black)
            p.setFont(qf)
            c = QColor(self.accent.lighter(160))
            c.setAlphaF(0.35 * a)
            p.setPen(c)
            p.drawText(QPointF(W * 0.1, H * 0.42), "“")
            f, lines = _fit(sc["text"] or sc["heading"], 50, W * 0.72, 4, QFont.DemiBold)
            fm = QFontMetricsF(f)
            y = (H - fm.height() * 1.08 * len(lines)) / 2 - 20
            h = self._text(p, lines, f, y, a, stagger_t=lt)
            if sc["heading"] and sc["text"]:
                sf = _font(28, QFont.Normal)
                self._text(p, ["— " + sc["heading"]], sf, y + h + 24, a * ease((lt - 0.8) / 0.6), QColor(255, 255, 255, 190))
        p.restore()

    def frame(self, t: float, idx: int, lt: float, dur: float, total: float) -> QImage:
        img = QImage(W, H, QImage.Format_ARGB32)
        p = QPainter(img)
        p.setRenderHint(QPainter.Antialiasing)
        p.setRenderHint(QPainter.TextAntialiasing)
        self.background(p, t)
        self.scene(p, self.story["scenes"][idx], lt, dur)
        p.fillRect(QRectF(0, H - 5, W * min(1.0, t / total), 5), QColor(255, 255, 255, 120))  # progress
        p.end()
        return img


# ---- making the video ----------------------------------------------------------------------------------------------
def slug(title: str) -> str:
    return (re.sub(r"[^\w]+", "-", title.lower()).strip("-")[:48] or "video")


def make(story: dict, out_dir: Path | None = None, progress=None) -> dict:
    """Render the script to an MP4. Returns {"path", "seconds", "scenes"} or {"error"}."""
    helper = helper_path()
    if not helper:
        return {"error": "The video maker isn't installed in this copy of Roxxe."}
    story = clean(story)
    out_dir = out_dir or Path.home() / "Movies" / "Roxxe"
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{slug(story['title'])}.mp4"
    n = 2
    while out.exists():
        out = out_dir / f"{slug(story['title'])}-{n}.mp4"
        n += 1
    started = time.time()
    with tempfile.TemporaryDirectory() as tmp:
        tmpd = Path(tmp)
        clips, spoken = [], []
        for i, sc in enumerate(story["scenes"]):
            clip, secs = None, 0.0
            if story["voice"] and sc["say"] and sys.platform == "darwin":
                try:
                    clip = tmpd / f"s{i}.wav"
                    secs = _say(sc["say"], clip)
                except Exception as exc:  # noqa: BLE001 - no voice for this scene, the video still works
                    log.info("voice for scene %d failed: %s", i, exc)
                    clip, secs = None, 0.0
            clips.append(clip)
            spoken.append(secs)
        lengths = [scene_seconds(sc, s) for sc, s in zip(story["scenes"], spoken)]
        audio = voice_over(story["scenes"], lengths, clips, tmpd / "voice") if any(clips) else None
        total = sum(lengths)
        painter = Painter(story)
        cmd = [str(helper), str(out), str(W), str(H), str(FPS)] + ([str(audio)] if audio else [])
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        frames = int(total * FPS)
        t0, idx = 0.0, 0
        try:
            for f in range(frames):
                t = f / FPS
                while idx < len(lengths) - 1 and t >= t0 + lengths[idx]:
                    t0 += lengths[idx]
                    idx += 1
                img = painter.frame(t, idx, t - t0, lengths[idx], total)
                proc.stdin.write(bytes(img.constBits()))
                if progress and f % FPS == 0:
                    progress(int(100 * f / frames))
            proc.stdin.close()
        except BrokenPipeError:
            pass
        err = proc.stderr.read()
        proc.stdout.read()
        proc.wait(timeout=600)
        if proc.returncode != 0 or not out.exists():
            return {"error": "Making the video failed: " + err.decode(errors="replace")[-300:]}
    log.info("video made: %s (%.0f s of video in %.0f s)", out, total, time.time() - started)
    return {"path": str(out), "seconds": round(total, 1), "scenes": len(story["scenes"]),
            "voice": bool(audio), "took": round(time.time() - started, 1)}
