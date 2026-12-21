"""Try out a page Roxxe just wrote, the way a person would: open it out of sight, press every button, and see what
happens. Finds what reading the code can't: a counter that stays at 0, a button that does nothing, an error on a click.

The page can't reach the internet and nothing it does is kept (a private, throwaway profile). Runs as its own small
program (see command()), so a page stuck in an endless loop can simply be stopped."""
from __future__ import annotations

import json
import sys

LIMIT_S = 20

# runs inside the page before its own script
WATCH = r"""
window.__errs = [];
window.addEventListener('error', e => window.__errs.push(String(e.message || 'error')));
window.addEventListener('unhandledrejection', e => window.__errs.push(String(e.reason)));
window.__said = 0;
window.alert = () => { window.__said++; };
window.confirm = () => { window.__said++; return true; };
window.prompt = () => { window.__said++; return '5'; };
window.open = () => { window.__said++; return null; };
window.print = () => { window.__said++; };
"""

# presses each button (twice round: "stop" or "clear" only does something after another one was used)
PRESS = r"""
(async () => {
  const wait = ms => new Promise(r => setTimeout(r, ms));
  const seen = el => { const r = el.getBoundingClientRect(), s = getComputedStyle(el);
    return r.width > 0 && r.height > 0 && s.visibility !== 'hidden' && s.display !== 'none' && !el.disabled; };
  const fill = () => document.querySelectorAll('input,textarea,select').forEach(i => {
    if (i.value || i.disabled || i.readOnly) return;
    const t = (i.type || '').toLowerCase();
    if (['checkbox','radio','file','button','submit','reset','hidden','color','range'].includes(t)) return;
    i.value = t === 'number' ? '5' : t === 'date' ? '2026-01-15' : t === 'time' ? '10:30' : t === 'email' ? 'a@b.co' : 'test';
    i.dispatchEvent(new Event('input', {bubbles: true})); i.dispatchEvent(new Event('change', {bubbles: true})); });
  /* other numbers, without telling the page: one that already worked it out as you typed has something new to do */
  const change = () => document.querySelectorAll('input,textarea').forEach(i => {
    if (i.readOnly || i.disabled) return;
    if (i.value === '5') i.value = '7'; else if (i.value === 'test') i.value = 'test two'; });
  const look = () => { let s = document.documentElement.outerHTML + '|' + window.__said + '|' + scrollY + '|' + location.hash;
    document.querySelectorAll('input,textarea,select').forEach(i => s += '|' + i.value + i.checked);
    document.querySelectorAll('canvas').forEach(c => { try { s += c.toDataURL(); } catch (e) {} });
    document.querySelectorAll('audio,video').forEach(m => s += m.paused + m.currentTime);
    return s; };
  const name = b => (b.innerText || b.value || b.getAttribute('aria-label') || b.id || 'button').trim().replace(/\s+/g, ' ').slice(0, 40);
  document.addEventListener('submit', e => { setTimeout(() => { if (!e.defaultPrevented) window.__said++; }, 0); });
  document.addEventListener('submit', e => e.preventDefault());
  const junk = () => { let s = document.body.innerText;  /* a sum gone wrong, on show */
    document.querySelectorAll('input,textarea').forEach(i => s += ' ' + i.value);
    return (s.match(/\bNaN\b|\bundefined\b|\[object Object\]/) || [''])[0]; };
  const words = () => [...document.querySelectorAll('input,textarea')].some(i => i.value.startsWith('test'));  /* our own typing */
  const shows = [];
  const worked = {}, all = {}, tried = {}, errs = [], t0 = Date.now();
  const onload = window.__errs.slice();
  for (let round = 0; round < 2; round++) {
    const list = [...document.querySelectorAll('button,input[type=button],input[type=submit],[role=button],[onclick]')].filter(seen).slice(0, 25);
    for (const b of list) {
      if (!b.isConnected || !seen(b) || Date.now() - t0 > 12000) continue;
      const n = name(b), e0 = window.__errs.length; all[n] = 1;
      if (worked[n] && round) continue;
      tried[n] = (tried[n] || 0) + 1;
      fill(); if (round) change();
      const before = look(), j0 = junk(); b.click(); await wait(30);
      let same = look() === before;
      for (let k = 0; same && k < (round ? 6 : 2); k++)  /* a timer needs a second to show */ { await wait(200); same = look() === before; }
      if (!same) worked[n] = 1;
      if (!j0 && junk() && !words()) shows.push([n, junk()]);
      if (window.__errs.length > e0) errs.push([n, window.__errs[e0]]);
    } }
  window.__result = JSON.stringify({onload, errs, shows, dead: Object.keys(all).filter(n => !worked[n] && tried[n] > 1), buttons: Object.keys(all).length});
})();
"""


def problems(result: dict) -> list[str]:
    """What went wrong, in words the AI can fix."""
    if result.get("frozen"):
        return ["the page freezes (an endless loop) when it opens or a button is pressed"]
    out = [f"when the page opens: {e}" for e in dict.fromkeys(result.get("onload") or [])]
    bad = {}
    for button, err in result.get("errs") or []:
        bad.setdefault(button, err)
    out += [f'pressing "{b}" gives an error: {e}' for b, e in bad.items()]
    for button, junk in result.get("shows") or []:
        if button not in bad:
            bad[button] = junk
            out.append(f'pressing "{button}" shows "{junk}" instead of a real answer (is there a box to type each number in?)')
    quiet = ("stop", "pause", "reset", "clear", "cancel", "close", "undo", "back", "previous", "prev")
    out += [f'pressing "{b}" does nothing' for b in result.get("dead") or []
            if b not in bad and not any(w in b.lower().split() for w in quiet)]
    return out[:6]


def run(path: str, finish) -> None:
    """Try the page, then call finish(result), which ends the program (closing a web view tidily can crash Qt)."""
    import os

    os.environ["QT_QPA_PLATFORM"] = "offscreen"  # nothing shows on screen
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-gpu --mute-audio"
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtWebEngineCore import (QWebEnginePage, QWebEngineProfile, QWebEngineScript,
                                         QWebEngineUrlRequestInterceptor)
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(["pagecheck"])
    start = QUrl.fromLocalFile(path)

    class NoInternet(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, info):  # noqa: N802
            url = info.requestUrl()
            if url.scheme() not in ("data", "blob") and url.path() != start.path():
                info.block(True)  # no internet, and no other files on this Mac

    class Page(QWebEnginePage):
        def javaScriptConsoleMessage(self, *a):  # noqa: N802
            pass

        def acceptNavigationRequest(self, url, kind, main):  # noqa: N802
            return url.path() == start.path() or url.scheme() in ("about", "data")

    profile = QWebEngineProfile()  # off the record: nothing is kept
    guard = NoInternet()
    profile.setUrlRequestInterceptor(guard)
    script = QWebEngineScript()
    script.setSourceCode(WATCH)
    script.setInjectionPoint(QWebEngineScript.InjectionPoint.DocumentCreation)
    script.setWorldId(QWebEngineScript.ScriptWorldId.MainWorld)
    profile.scripts().insert(script)
    page = Page(profile)
    view = QWebEngineView()
    view.setPage(page)
    view.resize(1100, 800)
    view.show()
    got: dict = {}

    def done(value):
        if value:
            got.clear()
            got.update(json.loads(value))
            finish(got)

    timer = QTimer()
    timer.setInterval(150)
    timer.timeout.connect(lambda: page.runJavaScript("window.__result || ''", done))

    def loaded(ok):
        if not ok or timer.isActive():
            return
        got["frozen"] = True  # until the answer comes back
        QTimer.singleShot(400, lambda: (page.runJavaScript(PRESS), timer.start()))

    page.loadFinished.connect(loaded)
    QTimer.singleShot(LIMIT_S * 1000, lambda: finish(got))
    page.load(start)
    app.exec()


def command(path: str) -> list[str]:
    if getattr(sys, "frozen", False):  # inside Roxxe.app: the same program, started in this mode
        return [sys.executable, "--pagecheck", path]
    return [sys.executable, "-m", "companion.pagecheck", path]


async def check(html: str) -> dict:
    """{"ok": it could be tried, "problems": [...], "buttons": how many}. Never raises: no answer = ok False."""
    import asyncio
    import tempfile
    from pathlib import Path

    with tempfile.TemporaryDirectory(prefix="roxxe-page-") as d:
        f = Path(d).resolve() / "page.html"
        f.write_text(html, encoding="utf-8")
        proc = None
        try:
            proc = await asyncio.create_subprocess_exec(
                *command(str(f)), stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL,
                cwd=None if getattr(sys, "frozen", False) else str(Path(__file__).resolve().parents[1]))
            out, _ = await asyncio.wait_for(proc.communicate(), LIMIT_S + 15)
            return json.loads(out.decode().strip().splitlines()[-1])
        except Exception:  # noqa: BLE001 - couldn't try it (no web view, stopped...): the caller says so
            return {"ok": False, "problems": [], "buttons": 0}
        finally:
            if proc is not None and proc.returncode is None:  # "Stop", or it took too long
                proc.kill()


def main(path: str) -> None:
    import os

    def report(res: dict) -> None:
        print(json.dumps({"ok": bool(res), "problems": problems(res), "buttons": res.get("buttons", 0)}), flush=True)
        os._exit(0)

    run(os.path.abspath(path), report)


if __name__ == "__main__":
    main(sys.argv[1])
