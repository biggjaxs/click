"""What people say to use the connected plugins ("check my email", "what's on my calendar tomorrow",
"send a slack message to #general saying hi", "search notion for X"...): words -> (what, details)."""
from __future__ import annotations

import re

_I = re.I
PATTERNS = [
    ("gmail_search", re.compile(r"\b(?:search|look\s+(?:through|in)|check)\s+(?:my\s+|the\s+)?(?:e-?mails?|gmail|inbox|mail)\s+"
                                r"(?:for|about)\s+(?P<q>.+)$|\bfind\s+(?:the\s+|my\s+|an?\s+)?e-?mails?\s+(?P<q2>(?:from|about|"
                                r"with)\s+.+)$", _I)),
    ("gmail_check", re.compile(r"^(?:(?:can\s+you|could\s+you|please)\s+)?(?:check|read|show(?:\s+me)?|go\s+through|"
                               r"what'?s\s+in|see)\s+(?:my\s+|the\s+)?(?:new\s+|latest\s+|unread\s+|recent\s+)?(?:e-?mails?|"
                               r"gmail|inbox|mail)\b(?:\s+(?:inbox|for\s+me|please|now))?$|\b(?:do\s+i\s+have|did\s+i\s+get|"
                               r"got|are\s+there)\s+(?:any\s+)?(?:new\s+|unread\s+)?e-?mails?\b|\bany\s+new\s+e-?mails?\b|"
                               r"\bwhat\s+(?:new\s+)?e-?mails?\s+(?:do\s+i\s+have|came\s+in|did\s+i\s+get)", _I)),
    ("gmail_write", re.compile(r"^(?:(?:can\s+you|please)\s+)?(?:send|write|draft|compose|shoot)?\s*(?:an?\s+)?(?:e-?mail|gmail)\s+"
                               r"(?:to\s+)?(?P<to>[\w.+-]+@[\w-]+\.[\w.-]+|[A-Za-z][\w'-]*(?:\s+[A-Z][\w'-]*)?)\s+"
                               r"(?P<how>saying|about|that|to\s+say|asking|telling\s+(?:them|him|her))\s+(?P<what>.+)$", _I)),
    ("gcal_add", re.compile(r"^(?:(?:can\s+you|please)\s+)?(?:add|put|schedule|create|make)\s+(?:an?\s+(?:event|meeting|"
                            r"appointment)\s+(?:called\s+|for\s+)?)?(?P<what>.+?)\s+(?:to|on|in|into)\s+(?:my\s+)?(?:google\s+)?"
                            r"calendar\b\s*(?P<when>.*)$", _I)),
    ("gcal_list", re.compile(r"\b(?:what'?s|what\s+is|anything|what\s+do\s+i\s+have|what\s+have\s+i\s+got|show(?:\s+me)?|"
                             r"check|read|how\s+busy\s+am\s+i)\b.{0,25}\b(?:calendar|schedule|agenda|planned|meetings?|"
                             r"events?)\b|\bam\s+i\s+(?:busy|free)\b", _I)),
    ("slack_send", re.compile(r"^(?:(?:can\s+you|please)\s+)?(?:send|post|write|say|tell)\s+(?:a\s+)?(?:slack\s+)?"
                              r"(?:message\s+)?(?:to\s+|in\s+|on\s+)?(?:slack\s+)?(?:(?:in\s+|to\s+)?#|(?:the\s+)?channel\s+)"
                              r"(?P<ch>[\w-]+)(?:\s+(?:on|in)\s+slack)?\s*(?:saying|that\s+says|that|:|,)?\s+(?P<msg>.+)$|"
                              r"^slack\s+#(?P<ch2>[\w-]+)[:,]?\s+(?P<msg2>.+)$", _I)),
    ("slack_read", re.compile(r"\b(?:what'?s\s+new|catch\s+me\s+up|anything\s+new|what'?s\s+happening|read|check|what\s+did\s+"
                              r"(?:people|they)\s+say)\b.*\bslack\b(?:.*?#?\b(?:in\s+|on\s+)?#?(?P<ch>[\w-]+)\s*$)?", _I)),
    ("notion_search", re.compile(r"\b(?:search|look\s+in|check)\s+(?:my\s+)?notion\s+(?:for|about)\s+(?P<q>.+)$|"
                                 r"\bfind\s+(?P<q2>.+?)\s+in\s+(?:my\s+)?notion$", _I)),
    ("notion_save", re.compile(r"^(?:(?:can\s+you|please)\s+)?(?:save|add|put|write|jot)\s+(?:this\s+|that\s+)?(?:down\s+)?"
                               r"(?:to|in|into|on)\s+(?:my\s+)?notion\s*[:,-]?\s*(?P<t>.+)$|^(?:make|create)\s+(?:a\s+)?notion\s+"
                               r"page\s+(?:called|named|titled|about)\s+(?P<t2>.+)$", _I)),
    ("discord_post", re.compile(r"^(?:(?:can\s+you|please)\s+)?(?:post|send|say|share)\s+(?:this\s+|a\s+message\s+)?(?:to|in|on)\s+"
                                r"(?:my\s+|the\s+)?discord\s*[:,-]?\s*(?P<t>.+)$|^(?:post|send|say|share)\s+(?P<t2>.+?)\s+"
                                r"(?:to|in|on)\s+(?:my\s+|the\s+)?discord$", _I)),
    ("spotify_now", re.compile(r"\bwhat'?s\s+(?:playing|this\s+song|on)\b.*\bspotify\b|\bspotify\b.*\bwhat'?s\s+playing\b|"
                               r"^what\s+(?:song|track)\s+is\s+(?:this|playing)", _I)),
    ("reminders_list", re.compile(r"^(?:(?:can\s+you|please)\s+)?(?:what\s+are|show(?:\s+me)?|list|read(?:\s+me)?|check)\s+"
                                  r"(?:all\s+)?(?:of\s+)?my\s+reminders\b|\bwhat\s+reminders\s+do\s+i\s+have\b|"
                                  r"^(?:my\s+)?reminders\??$", _I)),
    ("notes_search", re.compile(r"\bsearch\s+(?:through\s+|in\s+)?(?:my\s+|the\s+)?notes\s+(?:for|about)\s+(?P<q>.+)$|"
                                r"\bfind\s+(?:the\s+|my\s+)?notes?\s+(?:about|with|on|that\s+mentions?)\s+(?P<q2>.+)$", _I)),
]
NEEDS = {"gmail_search": "gmail", "gmail_check": "gmail", "gmail_write": "gmail", "gcal_add": "gcal", "gcal_list": "gcal",
         "slack_send": "slack", "slack_read": "slack", "notion_search": "notion", "notion_save": "notion",
         "discord_post": "discord", "spotify_now": "spotify", "reminders_list": "reminders_notes",
         "notes_search": "reminders_notes"}
# said the service's name out loud: if it isn't connected, say how (otherwise the rest of Roxxe answers as before)
NAMED = re.compile(r"\b(?:gmail|google\s+calendar|slack|notion|discord|spotify)\b", _I)


def parse(text: str) -> tuple[str, dict] | None:
    t = (text or "").strip().rstrip("?!. ")
    for kind, rx in PATTERNS:
        m = rx.search(t)
        if m:
            g = {k: (v or "").strip() for k, v in m.groupdict().items()}
            for a, b in (("q2", "q"), ("ch2", "ch"), ("msg2", "msg"), ("t2", "t")):
                if g.get(a) and not g.get(b):
                    g[b] = g[a]
            if kind == "gmail_write" and re.match(r"^(?:my|the|a|an|this|that|it|them)$", g.get("to", ""), _I):
                continue
            if kind == "slack_read" and g.get("ch", "").lower() in ("slack", "me", "up", "new", "today"):
                g["ch"] = ""
            return kind, g
    return None


YES_SEND = re.compile(r"^\s*(?:yes|yeah|yep|yup|sure|ok(?:ay)?|do\s+it|go\s+ahead)?[,!\s]*(?:send|post)\s*(?:it|that|now|it\s+now)?"
                      r"\s*[.!]*$|^\s*(?:yes|yeah|yep|sure|ok(?:ay)?|go\s+ahead|do\s+it)\s*[.!]*$", _I)
NO_SEND = re.compile(r"^\s*(?:no|nope|nah|don'?t|do\s+not|cancel|stop|wait|keep\s+(?:it\s+)?(?:as\s+(?:a\s+)?)?draft|not\s+yet|"
                     r"never\s*mind)\b", _I)


def day_of(text: str):
    """'tomorrow' -> (date, 'tomorrow'); 'this week' -> (monday..., 'this week', 7)."""
    import datetime as dt

    t = (text or "").lower()
    today = dt.date.today()
    if "tomorrow" in t:
        return today + dt.timedelta(days=1), "tomorrow", 1
    if re.search(r"\bthis\s+week\b|\bweek\b", t):
        return today, "for the next 7 days", 7
    days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    for i, d in enumerate(days):
        if re.search(rf"\b{d}\b", t):
            ahead = (i - today.weekday()) % 7 or 7
            return today + dt.timedelta(days=ahead), f"on {d.capitalize()}", 1
    return today, "today", 1
