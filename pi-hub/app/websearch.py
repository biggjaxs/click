"""Web search from the Pi. Only the search words leave the box (no account, no API key, no cloud AI)."""
from __future__ import annotations

import asyncio
import html
import ipaddress
import re
import socket
from urllib.parse import urlparse

import httpx

from .memory import looks_sensitive

USER_AGENT = "Mozilla/5.0 (X11; Linux aarch64) Roxxe/1.0"


def scrub_query(query: str) -> str:
    """Refuse queries that contain secrets; trim to a sane length."""
    query = " ".join(query.split())[:300]
    if looks_sensitive(query):
        raise ValueError("That search contains something that looks private (a password, card or ID number), "
                         "so I won't send it to a search engine.")
    return query


_CACHE: dict[tuple, tuple[float, list]] = {}  # searches made while typing are reused when Enter is pressed
CACHE_S = 300


async def web_search(query: str, max_results: int = 5) -> list[dict]:
    query = scrub_query(query)
    import time as _t

    key = (query.lower(), max_results)
    hit = _CACHE.get(key)
    if hit and _t.time() - hit[0] < CACHE_S:
        return list(hit[1])
    res = await _web_search(query, max_results)
    if res:
        _CACHE[key] = (_t.time(), res)
        if len(_CACHE) > 200:
            for k in sorted(_CACHE, key=lambda k: _CACHE[k][0])[:50]:
                _CACHE.pop(k, None)
    return res


async def _web_search(query: str, max_results: int = 5) -> list[dict]:

    def _run():
        try:
            from ddgs import DDGS
        except ImportError:  # older package name
            from duckduckgo_search import DDGS
        # the free search services fail now and then: try a few in turn before giving up
        last = None
        for backend in ("auto", "duckduckgo", "bing", "brave", "mojeek"):
            try:
                with DDGS() as ddgs:
                    got = list(ddgs.text(query, max_results=max_results, backend=backend))
                if got:
                    return got
            except Exception as exc:  # noqa: BLE001
                last = exc
                continue
        if last:
            raise last
        return []

    results = await asyncio.to_thread(_run)
    return [{"title": r.get("title", ""), "url": r.get("href") or r.get("url", ""), "snippet": r.get("body", "")}
            for r in results]


def _is_public_host(host: str) -> bool:
    try:
        for info in socket.getaddrinfo(host, None):
            ip = ipaddress.ip_address(info[4][0])
            if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
                return False
        return True
    except (socket.gaierror, ValueError):
        return False


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript|svg|header|footer|nav)[^>]*>.*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</div>|</h[1-6]>|</li>", "\n", raw)
    text = html.unescape(re.sub(r"<[^>]+>", " ", raw))
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


async def fetch_page(url: str, max_chars: int = 6000) -> dict:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ValueError("Only http(s) web pages can be opened.")
    if not await asyncio.to_thread(_is_public_host, parsed.hostname):
        raise ValueError("For safety I only open public web pages, not addresses on your home network.")
    from . import outside

    async def still_public(req):  # a public page can forward to an address inside the office: check every hop
        if not await asyncio.to_thread(_is_public_host, req.url.host):
            raise ValueError("For safety I only open public web pages, not addresses on your home network.")

    async with httpx.AsyncClient(timeout=15, follow_redirects=True, headers={"User-Agent": USER_AGENT},
                                 event_hooks={"request": [still_public]}) as client:
        r = await client.get(url)
        r.raise_for_status()
        ctype = r.headers.get("content-type", "")
        if "html" not in ctype and "text" not in ctype:
            raise ValueError(f"That page is not text ({ctype}).")
        text = html_to_text(r.text) if "html" in ctype else r.text
    return {"url": str(r.url), "text": outside.clean(text[:max_chars]), "truncated": len(text) > max_chars}
