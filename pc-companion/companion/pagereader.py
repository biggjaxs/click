"""Read a company's website the way a person's browser shows it.

Many sites today are JavaScript apps (made with site builders or AI tools): their raw pages hold only a title, and the
words appear once the browser runs the page. Roxxe's plain reader then sees nothing. This opens each page out of sight
in Roxxe's own browser engine, waits until the words stop changing, and hands back the page without its scripts.

Same website only (links to other sites are never followed), no pictures, video or fonts are downloaded (faster), and
nothing is kept (a private, throwaway profile). Runs as its own small program, so a stuck page can simply be stopped."""
from __future__ import annotations

import ipaddress
import json
import re
import sys
import time

LIMIT_S = 150          # the whole site
PAGE_S = 9             # one page, at most
MAX_PAGES = 40
_SKIP = re.compile(r"\.(?:pdf|jpe?g|png|gif|webp|svg|zip|mp4|mp3|docx?|xlsx?)$|/(?:log-?in|sign-?in|sign-?up|register|"
                   r"account|cart|checkout|forgot-password|reset-password|admin|wp-admin)\b", re.I)

# a copy of the page without its scripts and styles (only the words, links and machine-readable details are needed)
GRAB = r"""
(() => {
  const d = document.documentElement.cloneNode(true);
  d.querySelectorAll('script:not([type="application/ld+json"]),style,noscript,svg,iframe,link').forEach(n => n.remove());
  const links = [...document.querySelectorAll('a[href]')].map(a => a.href);
  return JSON.stringify({url: location.href, title: document.title, html: '<!DOCTYPE html>' + d.outerHTML, links,
                         words: (document.body ? document.body.innerText : '').length});
})()
"""


def _private(host: str) -> bool:
    host = (host or "").strip("[]").lower()
    if host in ("localhost", "") or host.endswith((".local", ".localhost", ".internal", ".lan")):
        return True
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        return False
    return ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast


def same_site(a: str, b: str) -> bool:
    from urllib.parse import urlparse

    return (urlparse(a).hostname or "").removeprefix("www.") == (urlparse(b).hostname or "").removeprefix("www.")


def clean(u: str) -> str:
    from urllib.parse import urldefrag

    return urldefrag(u)[0].rstrip("/")


def run(start: str, limit: int, emit, finish, also: list[str] | None = None) -> None:
    import os

    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    os.environ["QTWEBENGINE_CHROMIUM_FLAGS"] = "--disable-gpu --mute-audio"
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtWebEngineCore import QWebEnginePage, QWebEngineProfile, QWebEngineUrlRequestInterceptor
    from PySide6.QtWebEngineWidgets import QWebEngineView
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(["pagereader"])
    from PySide6.QtWebEngineCore import QWebEngineUrlRequestInfo

    Kind = QWebEngineUrlRequestInfo.ResourceType  # noqa: N806
    heavy = {Kind.ResourceTypeImage, Kind.ResourceTypeMedia, Kind.ResourceTypeFontResource,
             Kind.ResourceTypeFavicon}

    class Guard(QWebEngineUrlRequestInterceptor):
        def interceptRequest(self, info):  # noqa: N802
            url = info.requestUrl()
            if url.scheme() in ("data", "blob"):
                return
            if url.scheme() not in ("http", "https") or _private(url.host()) or info.resourceType() in heavy:
                info.block(True)

    class Page(QWebEnginePage):
        def javaScriptConsoleMessage(self, *a):  # noqa: N802
            pass

        def acceptNavigationRequest(self, url, kind, main):  # noqa: N802
            # the page may move itself around its own site (apps do), never to another site
            return not main or url.scheme() in ("about", "data") or same_site(url.toString(), start)

        def javaScriptAlert(self, *a):  # noqa: N802
            pass

        def javaScriptConfirm(self, *a):  # noqa: N802
            return False

    profile = QWebEngineProfile()  # off the record: no cookies or history kept
    guard = Guard()
    profile.setUrlRequestInterceptor(guard)
    page = Page(profile)
    view = QWebEngineView()
    view.setPage(page)
    view.resize(1280, 900)
    view.show()

    t0 = time.monotonic()
    todo: list[str] = [clean(start)] + [clean(u) for u in (also or []) if same_site(u, start)]
    done: set[str] = set()
    state = {"url": "", "since": 0.0, "last": -1, "steady": 0, "n": 0}
    poll = QTimer()
    poll.setInterval(350)

    def next_page():
        while todo and (todo[0] in done or _SKIP.search(todo[0])):
            todo.pop(0)
        if not todo or state["n"] >= limit or time.monotonic() - t0 > LIMIT_S:
            poll.stop()
            finish()
            return
        url = todo.pop(0)
        done.add(url)
        state.update(url=url, since=time.monotonic(), last=-1, steady=0)
        page.load(QUrl(url))
        poll.start()

    def got(value):
        if not value or not state["url"]:
            return
        try:
            d = json.loads(value)
        except ValueError:
            return
        waited = time.monotonic() - state["since"]
        words = int(d.get("words") or 0)
        state["steady"] = state["steady"] + 1 if words == state["last"] and words > 0 else 0
        state["last"] = words
        if state["steady"] < 2 and waited < PAGE_S:  # still drawing
            return
        poll.stop()
        here = clean(d.get("url") or state["url"])
        done.add(here)
        state["url"] = ""
        if words and same_site(here, start):
            state["n"] += 1
            emit({"url": here, "title": d.get("title") or "", "html": d.get("html") or ""})
            for link in d.get("links") or []:
                c = clean(link)
                if c.startswith(("http://", "https://")) and same_site(c, start) and c not in done and c not in todo:
                    todo.append(c)
        QTimer.singleShot(150, next_page)  # polite to the company's own site

    poll.timeout.connect(lambda: page.runJavaScript(GRAB, got) if state["url"] else None)
    QTimer.singleShot(int((LIMIT_S + 10) * 1000), finish)
    next_page()
    app.exec()


def command(url: str, limit: int, also: list[str] | None = None) -> list[str]:
    more = [u for u in (also or []) if re.match(r"https?://", u)][:MAX_PAGES]
    if getattr(sys, "frozen", False):  # inside Roxxe.app: the same program, started in this mode
        return [sys.executable, "--pageread", url, str(limit), *more]
    return [sys.executable, "-m", "companion.pagereader", url, str(limit), *more]


async def read_site(url: str, limit: int = MAX_PAGES, also: list[str] | None = None) -> list[dict]:
    """[{"url", "title", "html"}] for the site's pages as a browser shows them (also: other addresses of the site to
    visit, such as the ones in its site map). Never raises: [] if it couldn't."""
    import asyncio
    from pathlib import Path
    from urllib.parse import urlparse

    if not re.match(r"https?://", url or "") or _private(urlparse(url).hostname or ""):
        return []
    pages: list[dict] = []
    proc = None
    try:
        proc = await asyncio.create_subprocess_exec(
            *command(url, max(1, min(int(limit), MAX_PAGES)), also), stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL, limit=16 * 1024 * 1024,
            cwd=None if getattr(sys, "frozen", False) else str(Path(__file__).resolve().parents[1]))

        async def read():
            while True:
                line = await proc.stdout.readline()
                if not line:
                    return
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get("url"):
                    pages.append(d)

        await asyncio.wait_for(read(), LIMIT_S + 30)
    except Exception:  # noqa: BLE001 - stopped, too slow, no web engine: keep what came back
        pass
    finally:
        if proc is not None and proc.returncode is None:
            proc.kill()
    return pages


def main(argv: list[str]) -> None:
    """argv: the address, how many pages at most, then any other addresses of the site to visit."""
    import os

    def emit(d: dict) -> None:
        print(json.dumps(d), flush=True)

    run(argv[0], int(argv[1]) if len(argv) > 1 else MAX_PAGES, emit, lambda: os._exit(0), argv[2:])


if __name__ == "__main__":
    main(sys.argv[1:])
