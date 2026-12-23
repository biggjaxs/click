"""Everyday ways of asking -> the plain request the rest of Roxxe understands, and an honesty check on answers.

plainly("where are my downloads, open them") -> "open my downloads". Only whole, single requests are rewritten; anything
else comes back untouched. honest(...) catches the small AI claiming it did (or will do) something nobody did.
"""
from __future__ import annotations

import difflib
import re

_I = re.I
_LEAD = r"^\s*(?:(?:hey|ok|okay|yo|so|please|pls|roxxe|roxy)[,\s]+)*(?:(?:can|could|would|will)\s+(?:you|u)\s+)?(?:please\s+)?"
_END = r"(?:\s+(?:please|pls|now|for me|thanks|real quick))*\s*[.!?]*\s*$"
_WHEN = (r"(?:in\s+(?:an?|half\s+an?|\d+|one|two|three|four|five|ten|fifteen|twenty|thirty|forty[- ]five|sixty|a\s+few|a\s+couple(?:\s+of)?)\s*"
         r"(?:hours?|hrs?|minutes?|mins?|days?|weeks?)|at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?|tomorrow(?:\s+(?:morning|afternoon|night|at\s+\d{1,2}(?::\d{2})?\s*(?:am|pm)?))?|"
         r"tonight|later|on\s+(?:mon|tues|wednes|thurs|fri|satur|sun)day|(?:mon|tues|wednes|thurs|fri|satur|sun)day)")
_FOLDER = r"(?P<f>downloads?|desktop|documents?)"

_RULES = [
    # reminders said other ways
    (rf"{_LEAD}(?:do\s*n[o']?t|don't|never)\s+let\s+me\s+forget\s+(?:to\s+|about\s+)?(?P<w>.+?){_END}", r"remind me to \g<w>"),
    (rf"{_LEAD}{'(?P<t>' + _WHEN + ')'},?\s+(?:tell|remind|ping|nudge|poke|message|alert|notify)\s+me\s+(?:to\s+|about\s+)(?P<w>.+?){_END}", r"remind me to \g<w> \g<t>"),
    (rf"{_LEAD}(?:ping|nudge|poke|alert|notify|buzz|bug)\s+me\s+{'(?P<t>' + _WHEN + ')'}\s+(?:to\s+|about\s+)(?P<w>.+?){_END}", r"remind me to \g<w> \g<t>"),
    (rf"{_LEAD}(?:ping|nudge|poke|alert|notify|buzz|bug)\s+me\s+(?:to\s+|about\s+)(?P<w>.+?)\s+{'(?P<t>' + _WHEN + ')'}{_END}", r"remind me to \g<w> \g<t>"),
    # notes
    (rf"{_LEAD}(?:write|jot|note|take|put)\s+(?:this|that|it)\s+down\s*[:,\-–—]\s*(?P<w>.{{3,}}?)\s*$", r"make a note that says \g<w>"),
    (rf"{_LEAD}note\s+to\s+self\s*[:,\-–—]?\s*(?P<w>.{{3,}}?)\s*$", r"make a note that says \g<w>"),
    # messages: "tell sarah on messages that ..."
    (rf"{_LEAD}(?:tell|let)\s+(?P<who>(?!me\b|us\b|them\b|him\b|her\b)[a-z][\w'-]*)\s+(?:know\s+)?(?:on|in|over|through|via|by)\s+(?:i?messages?|text)\s+(?:that\s+)?(?P<w>.+?)\s*$",
     r"text \g<who> that \g<w>"),
    # folders and tidying
    (rf"{_LEAD}where(?:'s|\s+are|\s+is)?\s+(?:my|the)\s+{_FOLDER}(?:\s+folder)?[,?]?\s*(?:and\s+)?(?:then\s+)?(?:please\s+)?open\s+(?:them|it){_END}", r"open my \g<f>"),
    (rf"{_LEAD}(?:my|the)\s+{_FOLDER}(?:\s+folder)?\s+(?:is|are|looks?)\s+(?:such\s+|so\s+|really\s+|super\s+)?(?:an?\s+)?(?:total\s+|huge\s+|complete\s+)?(?:mess(?:y)?|disaster|cluttered)[,.;]?\s*"
     rf"(?:so\s+|and\s+|can\s+you\s+|could\s+you\s+|please\s+)*(?:tidy|clean|fix|sort|organi[sz]e|help)(?:\s+(?:it|them|me))?(?:\s+(?:up|out))?{_END}", r"organize my \g<f>"),
    # closing: "im done with excel close it"
    (rf"{_LEAD}i'?m\s+(?:done|finished|through)\s+(?:with|using)\s+(?P<a>[\w .]+?)[,.]?\s+(?:so\s+|you\s+can\s+|please\s+|go\s+ahead\s+and\s+)*(?:close|quit|exit|shut)\s+(?:it|that)(?:\s+down)?{_END}",
     r"close \g<a>"),
    (rf"{_LEAD}(?:go\s+to|jump\s+to|play|give\s+me)\s+the\s+(?P<n>next|previous|last)\s+(?:song|track|one){_END}", r"\g<n> song"),
    (rf"{_LEAD}(?:go\s+to\s+sleep|sleep|time\s+(?:to|for)\s+(?:sleep|bed))[,\s]+(?:computer|mac|laptop|macbook){_END}", r"put my mac to sleep"),
    (rf"{_LEAD}save\s+(?:this|the|my)\s+(?:file|document|doc|spreadsheet|sheet|work){_END}", r"save"),
    (rf"{_LEAD}i\s*(?:'d\s+like\s+to|wanna|want\s+to|need\s+to|gotta|have\s+to)\s+(?:use|get\s+(?:in)?to|go\s+(?:on|in)?to|be\s+in)\s+(?P<a>[\w .]+?){_END}", r"open \g<a>"),
]
_NOTTHING = r"(?!(?:it|that|this|them|him|her|you|me|myself|the\s+(?:news|customer|boss|team))\b)"
_RULES += [
    # apps said loosely ("lemme see my calendar", "slack please"): only real installed apps (checked in plainly)
    (rf"{_LEAD}(?:can|could|may)\s+i\s+(?:get|have|use|see)\s+(?:my\s+|the\s+)?(?P<a>[\w .]+?)(?:\s+(?:app|open|up))*{_END}", r"open \g<a>"),
    (rf"{_LEAD}(?:get|take|bring|let)\s+me\s+(?:in)?to\s+(?:my\s+|the\s+)?(?P<a>[\w .]+?){_END}", r"open \g<a>"),
    (rf"{_LEAD}i\s+(?:need|want|wanna)\s+(?:(?:to\s+)?(?:get|go|be|hop|jump)\s+(?:on|in|into|onto)\s+)?(?:my\s+|the\s+)?(?P<a>[\w .]+?)(?:\s+(?:open|up))?{_END}", r"open \g<a>"),
    (rf"{_LEAD}(?:shut|get\s+rid\s+of|kill|end|x\s+out(?:\s+of)?)\s+(?:my\s+|the\s+)?(?P<a>[\w .]+?)(?:\s+down)?{_END}", r"close \g<a>"),
    (rf"{_LEAD}(?:turn|switch)\s+off\s+(?:my\s+|the\s+)?(?P<a>[\w .]+?){_END}", r"close \g<a>"),
    (rf"{_LEAD}(?:start(?:\s+up)?|get|fire\s+up|boot\s+up|bring\s+up)\s+(?:my\s+|the\s+)?(?P<a>[\w .]+?)(?:\s+(?:up|running|going|started))?{_END}", r"open \g<a>"),
    (rf"^\s*(?:hey\s+)?(?:would|do)\s+you\s+mind\s+opening\s+(?:my\s+|the\s+|up\s+)?(?P<a>[\w .]+?){_END}", r"open \g<a>"),
    (rf"{_LEAD}open\s+(?:up\s+)?the\s+(?P<a>[\w .]+?)\s+app{_END}", r"open \g<a>"),
    (rf"{_LEAD}get\s+(?:some|a\s+little)\s+(?P<w>[\w &'-]{{2,30}}?)\s+(?:playing|going){_END}", r"play some \g<w>"),
    (rf"{_LEAD}(?:put|turn|start)\s+(?:on\s+)?my\s+(?P<w>(?:[\w'-]+\s+)?playlist)(?:\s+on)?{_END}", r"play my \g<w>"),
    (rf"{_LEAD}(?:open|go\s+to|pull\s+up|show\s+me)\s+(?:up\s+)?the\s+(?P<w>[a-z0-9-]{{3,20}})\s+(?:website|web\s*site|homepage|home\s+page){_END}", r"open \g<w>.com"),
    (rf"{_LEAD}skip\s+this\s+(?:trash|garbage|crap|one|mess)?{_END}", r"next song"),
    (rf"{_LEAD}reminder\s+for\s+(?P<t>tomorrow|tonight|(?:mon|tues|wednes|thurs|fri|satur|sun)day)\s*[:,\-]\s*(?:to\s+)?(?P<w>.+?){_END}", r"remind me to \g<w> \g<t>"),
    (rf"{_LEAD}tell\s+me\s+to\s+(?P<w>.+?)\s+(?P<t>in\s+(?:an?|\d+|half\s+an?)\s*(?:hours?|minutes?|mins?|hrs?)|at\s+\d{{1,2}}(?::\d{{2}})?\s*(?:am|pm)?|tomorrow|tonight){_END}", r"remind me to \g<w> \g<t>"),
    (rf"{_LEAD}make\s+(?:my\s+|the\s+)?(?P<a>[\w .]+?)\s+(?:go\s+away|disappear|close){_END}", r"close \g<a>"),
    (rf"{_LEAD}(?:set|make|add|create)\s+(?:an?\s+|me\s+a\s+)?reminder\s+(?:for|at)\s+(?P<t>\d{{1,2}}(?::\d{{2}})?\s*(?:am|pm)?|tomorrow|tonight|noon)\s*[,:\-]?\s+(?:to\s+)?(?P<w>[a-z].{{2,}}?){_END}", r"remind me to \g<w> at \g<t>"),
    (rf"{_LEAD}(?:put|write|add|save)\s+(?:it\s+|this\s+)?(?:down\s+)?in(?:to)?\s+my\s+notes\s+(?:app\s+)?(?:that|:)\s+(?P<w>.+?)\s*$", r"make a note that says \g<w>"),
    (rf"{_LEAD}(?:the\s+)?(?P<a>[\w .]+?)\s+app(?:\s+(?:please|pls|plz|open))?\s*[.!]*\s*$", r"open \g<a>"),
    (rf"{_LEAD}(?:lemme|let\s+me)\s+(?:see|check|look\s+at|use|get\s+(?:in)?to|into)\s+(?:my\s+|the\s+)?(?P<a>[\w .]+?){_END}", r"open \g<a>"),
    (rf"^\s*(?P<a>[\w .]+?)\s+(?:please|pls|plz)\s*[.!]*\s*$", r"open \g<a>"),
    (rf"{_LEAD}i\s+do\s*n[o']?t\s+need\s+(?P<a>[\w .]+?)(?:\s+any\s?more)?[,.]?\s+(?:so\s+|you\s+can\s+|please\s+)*(?:close|quit|exit|shut)\s+(?:it|that)(?:\s+down)?{_END}", r"close \g<a>"),
    # music
    (rf"{_LEAD}(?:can|could)\s+(?:we|i|you)\s+(?:get|have|put\s+on|play)\s+(?:some|a\s+little)\s+(?P<w>[\w &'-]{{2,40}}?)\s+(?:going|playing|on){_END}", r"play some \g<w>"),
    (rf"{_LEAD}i(?:'m|\s+am)?\s*(?:feel\s+like|feeling\s+like|in\s+the\s+mood\s+(?:for|to))\s+(?:listening\s+to|hear(?:ing)?)\s+(?P<w>(?:(?!food|pizza|coffee|lunch|dinner|breakfast|sleep|tea|ice).)+?){_END}", r"play \g<w>"),
    (rf"{_LEAD}(?:put|throw|turn|get)\s+(?:some|a\s+little)\s+(?P<w>country|jazz|rap|rock|pop|lofi|lo-fi|hip[- ]?hop|r&b|classical|reggae|music|tunes|beats|techno|house|blues|soul|metal|indie|edm|latin|christmas\s+music|"
     rf"[\w &'-]{{2,30}}\s+music)\s+on{_END}", r"play some \g<w>"),
    # sound and screen
    (rf"{_LEAD}(?:max(?:imum)?|full)\s+(?:volume|sound){_END}", r"volume 100"),
    (rf"{_LEAD}(?:volume|sound)\s+(?:to\s+)?(?:the\s+)?(?:max(?:imum)?|full|all\s+the\s+way(?:\s+up)?){_END}", r"volume 100"),
    (rf"{_LEAD}lock\s+(?:it|this|my\s+(?:stuff|things?))(?:\s+up)?[, ]+(?:i'?m|cause|because|cuz|while)\b.*$", r"lock my screen"),
    (rf"{_LEAD}(?:empty|clear|clean)(?:\s+out)?\s+(?:my|the|this)\s+(?:mac'?s?\s+|computer'?s?\s+)?(?:trash|garbage|recycle)\s*(?:can|bin|basket|folder)?{_END}", r"empty the trash"),
    # alarms and reminders without a verb
    (rf"{_LEAD}(?:an?\s+)?alarm\s+(?:for|at)\s+(?P<w>.+?){_END}", r"set an alarm for \g<w>"),
    (rf"{_LEAD}reminder\s*(?::|-|to\b|for\s+me\s+to\b)\s*(?P<w>.+?){_END}", r"remind me to \g<w>"),
    (rf"{_LEAD}(?:please\s+)?remember\s+to\s+(?!always\b|never\b)(?P<w>.+?){_END}", r"remind me to \g<w>"),
    (rf"{_LEAD}google\s+(?P<w>(?!(?:maps|docs|drive|sheets|calendar|chrome|slides|photos|meet)\b).{{3,}}?){_END}", r"search google for \g<w>"),
    (rf"{_LEAD}(?:post|put|share)\s+(?:something\s+)?(?:on|to)\s+(?P<s>facebook|fb|instagram|insta|twitter|tiktok|linkedin)\s+(?:that|saying|about)\s+(?P<w>.+?)\s*$",
     r"write a short \g<s> post that says \g<w>"),
    (rf"^\s*how\s+(?:do|can|to)\s*(?:i|you)?\s*(?:kill|stop|end)\s+(?:a|an|the)\s+(?:frozen\s+|stuck\s+)?(?:process|program|app)\b.*$", r"how do i force quit an app"),
]
_RULES = [(re.compile(a, _I), b) for a, b in _RULES]
_OPEN = re.compile(rf"{_LEAD}(?P<v>\S+)\s+(?:up\s+)?(?P<a>[a-z][\w .]{{2,24}}?){_END}", _I)
_VERBS = ("open", "launch", "start", "close", "quit", "exit")
_NOT_APPS = {"the", "a", "an", "my", "it", "this", "that", "up", "new", "file", "files", "folder", "tab", "window", "page", "site", "website", "door", "store", "shop"}


def _near_app(said: str, apps: list[str]) -> str | None:
    """'slak' -> 'Slack', only for a clear typo of an app that's really installed."""
    low = said.lower().strip()
    names = {a.lower(): a for a in apps}
    if low in names or len(low) < 4 or set(low.split()) & _NOT_APPS:
        return None
    got = difflib.get_close_matches(low, list(names), n=2, cutoff=0.8)
    return names[got[0]] if len(got) == 1 else None


_BARE_DAY = re.compile(r"(?<!\bon)(?<!\bnext)(?<!\bthis)(?<!\bevery)(?<!\bfor)(?<!\bby)(?<!\bbefore)(?<!\buntil)(?<!\babout)(?<!\bblack)(?<!\bgood)(?<!\bof)(?<!\bthe)(?<!\beach)"
                       r"\s+(?P<d>(?:mon|tues|wednes|thurs|fri|satur|sun)day)(?P<t>\s+(?:at\s+)?\d{1,2}(?::\d{2})?\s*(?:am|pm)?|\s+(?:morning|afternoon|night))?\s*[.!]*$", _I)


# ---- by the words in it, in any order ("trash is full, empty it", "im stepping away lock the mac") ------------------------
_NOT_ASKING = re.compile(
    r"^\W*(?:(?:hey|ok|so|and|but|well)\s+)?(?:(?:can|could) you (?:please )?(?:explain|tell|describe|write|teach|help)|what|whats|what's|why|how|hows|who|whos|when|where|which|is|are|was|were|does|do|did|should|would|will|has|have|had|if|tell me|explain|"
    r"describe|write|draft|list|give me|teach|show me how|define|translate)\b|\b(?:don't|dont|do not|never|didn't|didnt|won't|wont|can't|cant|not|yesterday|last (?:night|week|month|year)|already|used to|"
    r"was|were|had|went|told|said|locked|emptied|closed|opened|played|broke|broken|my (?:friend|boss|son|daughter|kid)|customers?|keys|door|the (?:shop|store|car|house|kitchen|cafe|building|street|office)|"
    r"meaning|difference|story|poem|essay|post|caption|ad|sphere|recipe|bakery|supplier)\b", _I)
_GIST = [
    (r"\b(?:trash|garbage|recycle bin)\b", r"\b(?:empty|clear|clean|delete|dump|get rid|take out)\b", "empty the trash"),
    (r"\b(?:mac|macbook|computer|laptop|screen|desk|leaving|stepping away|brb)\b", r"\block\b", "lock my screen"),
    (r"\b(?:screen|desktop|display|this|everything on)\b", r"\b(?:screenshot|screen shot|ss|snap(?:shot)?|capture|grab (?:a |an )?(?:pic|picture|image|shot))\b", "take a screenshot"),
    (r"\b(?:screenshot|screen shot)\b", r"\b(?:take|snap|grab|get|do|make|need|want|please|me|another|quick|one)\b", "take a screenshot"),
    (r"\b(?:music|song|track|tunes?|playlist|spotify playing)\b", r"\b(?:stop|pause|cut|kill|shut|off|quiet|silence|end|hush)\b", "pause the music"),
    (r"\b(?:music|song|tunes?)\b", r"\b(?:resume|unpause|continue|back on|keep playing)\b", "resume the music"),
    (r"\b(?:song|track)\b", r"\b(?:skip|next|different|another|change|hate|boring)\b", "next song"),
    (r"\b(?:song|track)\b", r"\b(?:back|previous|last|before)\b", "previous song"),
    (r"^\W*(?:some\s+|a\s+little\s+)?(?:music|tunes|songs)\b|\b(?:music|tunes|songs)\b", r"^\W*(?:some\s+)?(?:music|tunes)\W*$|\b(?:play|start|turn on|put on|on|want|need|going|please)\b", "play some music"),
    (r"\b(?:volume|sound|audio|music|speakers?|this|it|that)\b", r"\b(?:louder|can barely hear|barely hear|hard to hear|(?:way |so |too |really )+quiet|turn up|crank)\b", "turn the volume up"),
    (r"\b(?:volume|sound|audio|music|speakers?|this|it|that)\b", r"\b(?:quieter|softer|(?:way |so |too |really )+loud|blasting|turn down)\b", "turn the volume down"),
    (r"\b(?:volume|sound|audio)\b", r"\bup\b|\btoo (?:low|quiet|soft)\b|\b(?:higher|raise|increase|more)\b", "turn the volume up"),
    (r"\b(?:volume|sound|audio)\b", r"\bdown\b|\btoo high\b|\b(?:lower|reduce|decrease|less)\b", "turn the volume down"),
    (r"\b(?:volume|sound|audio)\b", r"\b(?:half|halfway|50)\b", "volume 50"),
    (r"\b(?:volume|sound|audio)\b", r"\b(?:off|mute|kill|cut|silence)\b", "mute"),
    (r"\b(?:screen|display|brightness)\b", r"\b(?:brighter|too dark|too dim|so dark|so dim|brightness up)\b", "turn the brightness up"),
    (r"\b(?:screen|display|brightness)\b", r"\b(?:dimmer|dim|darker|too bright|so bright|blinding|brightness down)\b", "turn the brightness down"),
    (r"\b(?:everything|screen|computer|mac|mode|theme)\b", r"\b(?:dark mode|go dark|make everything dark|dark theme|all dark)\b", "turn on dark mode"),
    (r"\b(?:wi-?fi|internet)\b", r"\b(?:off|disable|disconnect|kill)\b", "turn off wifi"),
    (r"\b(?:wi-?fi|internet)\b", r"\b(?:back on|on|enable|reconnect)\b", "turn on wifi"),
    (r"\b(?:mac|macbook|computer|laptop)\b", r"\bsleep\b", "put my mac to sleep"),
]
_GIST = [(re.compile(a, _I), re.compile(b, _I), to) for a, b, to in _GIST]
_FOLDER_RE = re.compile(rf"\b{_FOLDER}\b", _I)
_TIDY = re.compile(r"\b(?:tidy|clean|organi[sz]e|sort|declutter|neaten|straighten|in order|messy|mess)\b", _I)
_NAME = r"(?P<who>(?:my\s+(?:mom|mum|dad|wife|husband|brother|sister|son|daughter|boss|manager|partner|girlfriend|boyfriend|friend|coworker)|(?!(?:me|us|you|them|him|her|it|a|an|the|my|our|this|that|people|everyone|" \
        r"everybody|customers?|someone|about|all|how|what|why|when|where|who|if|to|jokes?|stories|time)\b)[a-z][a-z'-]+))"
_TELL = re.compile(rf"{_LEAD}(?:tell|let)\s+{_NAME}\s+(?:know\s+)?(?:that\s+)?(?P<w>(?:i|i'm|im|i'll|ill|we|we're|were|we'll|well|the|my|our|he|she|they|it|it's|its|thanks|happy|good|yes|no|ok)\b.+?)\s*$", _I)
_REPLY = re.compile(rf"{_LEAD}(?:reply|respond|write\s+back|get\s+back)\s+to\s+{_NAME}\s+(?:saying|and\s+say|with|that)\s+(?P<w>.+?)\s*$", _I)
_NOTE = re.compile(rf"{_LEAD}(?:write|save|make|add|start|take|leave|put)\s+(?:me\s+)?(?:a|another|this)\s+(?:quick\s+|new\s+)?note\s*(?::|-|,|saying\b|that\s+says\b)\s*(?P<w>.+?)\s*$", _I)
_MAIL = re.compile(rf"{_LEAD}(?:shoot|fire\s+off|drop|write|send)\s+(?:out\s+)?(?:a\s+|an\s+)(?:quick\s+|short\s+)?e-?mail\s+(?:over\s+)?to\s+(?P<w>.+?)\s*$", _I)


def gist(text: str) -> str | None:
    """A simple device request in any word order -> the plain command, or None. Never for questions, stories or the past."""
    t = re.sub(r"[\u2019\u2018]", "'", (text or "").strip())
    n = len(t.split())
    for rx, to in ((_TELL, "text {who} {w}"), (_REPLY, "text {who} {w}"), (_NOTE, "make a note that says {w}"), (_MAIL, "email {w}")):
        m = rx.match(t) if n <= 40 and "\n" not in t else None
        if m:
            return to.format(**m.groupdict())
    m = re.match(r"^\s*i\s+(?:gotta|got\s+to|need\s+to|have\s+to|must)\s+remember\s+to\s+(?P<w>.+?)\s*$", t, _I)
    if m:
        return "remind me to " + m.group("w")
    if n > 11 or t.endswith("?") or _NOT_ASKING.search(t):
        return None
    f = _FOLDER_RE.search(t)
    if f and _TIDY.search(t):
        return f"organize my {f.group('f')}"
    for noun, verb, to in _GIST:
        if noun.search(t) and verb.search(t):
            return to
    return None


# their own text to change ("make this sound nicer: ..."): said so the small AI changes it instead of answering it
_OWN = re.compile(rf"{_LEAD}(?P<how>(?:make|turn|say|rewrite|reword|rephrase|word|fix|correct|proofread|check|clean\s+up|polish|shorten|summari[sz]e|sum\s+up|tl;?dr)\b[^:\n]{{0,60}}?)\s*(?::|\n)\s*(?P<x>\S.{{8,}})$", _I | re.S)
_TRANSLATE = re.compile(rf"{_LEAD}(?:translate|say|how\s+do\s+(?:i|you)\s+say|what'?s|put)\s+[\"\u201c']?(?P<x>.{{2,300}}?)[\"\u201d']?\s+(?:in(?:to)?|to)\s+(?P<l>spanish|french|german|italian|portuguese|chinese|mandarin|"
                        r"japanese|korean|vietnamese|tagalog|arabic|russian|hindi|polish|dutch|english)\s*[?.!]*$", _I | re.S)


_POLISH = '''You polish short messages a business sends. The business is writing; "you" and "your" are the person reading. Keep who did what exactly the same, keep every fact, and add nothing new: no promises, offers, new questions, times, reasons, names, subject line or sign-off. Reply with only the polished message.

Message: "we're out of the blue ones"
Polished: "I'm sorry, but we're out of the blue ones right now."

Message: "you didnt pay us yet"
Polished: "Our records show we haven't received your payment yet. Could you take care of it when you have a moment?"

Message: "dont park in the back"
Polished: "Could you please avoid parking in the back? Thank you!"

Message: "ur table is ready hurry up"
Polished: "Good news: your table is ready! Please come over as soon as you can."

Now polish this one ({how}).
Message: "{x}"
Polished:'''


_ROTA = re.compile(rf"{_LEAD}(?:make|plan|create|build|write|draft|do|set\s+up|put\s+together|give\s+me)\s+(?:me\s+|us\s+)?(?:a|an|the|this\s+week'?s|next\s+week'?s)?\s*(?:(?:weekly|work|staff|shift|employee|team)\s+)*"
                   r"(?:schedule|rota|roster|shifts?)\s+(?:for|with)\s+(?:(?:my|our|the)\s+)?(?:(?P<n>\d{1,2}|two|three|four|five|six|seven|eight|nine|ten)\s+(?:\w+\s+)?(?:employees?|people|workers?|staff|cashiers?|bakers?|team\s+members?)|"
                   r"(?P<who>[a-z]+(?:\s*,\s*(?:and\s+)?[a-z]+)*\s*,?\s+and\s+[a-z]+))(?:\s+(?:for\s+)?(?:this|next|the|every|each)\s+week)?\s*[?.!]*$", _I)
_NUM = dict(zip("two three four five six seven eight nine ten".split(), range(2, 11)))


def rota(text: str) -> str | None:
    """"Plan a schedule for 3 employees this week": a fair starting table at once (the small AI took over a minute or searched the web)."""
    m = _ROTA.match(text or "")
    if not m:
        return None
    if m.group("who"):
        who = [w.capitalize() for w in re.split(r"\s*,\s*(?:and\s+)?|\s+and\s+", m.group("who")) if w]
        if any(w.lower() in ("the", "my", "our", "work", "school", "home", "me", "gym", "study", "sleep") for w in who):
            return None
    else:
        n = m.group("n").lower()
        n = _NUM.get(n) or int(n)
        if not 2 <= n <= 20:
            return None
        who = [f"Employee {i}" for i in range(1, n + 1)]
    days = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
    rows = []
    for i, w in enumerate(who):
        off = {(i * 2) % 7, (i * 2 + 1) % 7}  # two days off in a row, a different pair for each person
        rows.append(f"| {w} | " + " | ".join("off" if d in off else "work" for d in range(7)) + " |")
    return ("Here's a starting schedule. Everyone works 5 days and gets 2 days off in a row:\n\n| | " + " | ".join(days) + " |\n|" + "---|" * 8 + "\n" + "\n".join(rows) +
            "\n\nI don't know your opening hours or who can't work when, so check it before you share it.")


def own_text(text: str) -> str | None:
    m = _OWN.match(text or "")
    if m:
        how, x = m.group("how").strip().lower(), m.group("x").strip()
        if re.search(r"\b(?:watching|reading|page|video|screen|looking|call|meeting|website|article|note|notes|reminder|rule|file)\b", how):
            return None  # something on the screen or saved, not words they typed here
        if re.search(r"summar|sum\s+up|tl;?dr", how):
            return f"Summarize the text below in one or two sentences. Use only what it says; don't add advice.\n\nText: \"{x}\""
        if re.search(r"spell|grammar|proofread|typo|mistake|\bcorrect\b", how):
            return f"Correct the spelling and grammar of the text below. Change nothing else. Reply with only the corrected text.\n\nText: \"{x}\""
        if re.search(r"\b(?:sound|nice|polite|friend|profession|formal|short|better|clear|kind|warm|simple|rewrite|reword|rephrase|word|polish|clean)", how):
            return _POLISH.replace("{how}", how).replace("{x}", x)
    m = _TRANSLATE.match(text or "")
    if m and not re.search(r"\b(?:how|why|when|where|best|difference|weather|time)\b", m.group("x"), _I):
        return f"Translate \"{m.group('x').strip()}\" into {m.group('l').capitalize()}. Reply with only the translation."
    return None


def plainly(text: str, apps: list[str] | None = None) -> str:
    out = _plainly(text, apps)
    if out == text:
        from . import language

        g = gist(text)
        try:
            known = language.plan(text) if g else None
            only_app = known and all(s.get("skill") in ("open_app", "quit_app") for s in known["plan"]) \
                and re.search(r"\bmusic\b", text, _I) and not re.search(r"\b(?:and|then|app)\b|,", text, _I)
            if g and (_TELL.match(text) or _REPLY.match(text) or _NOTE.match(text) or not known
                      or only_app):  # already understood: leave their own words alone ("turn on some music" isn't "open Music")
                out = g
        except Exception:  # noqa: BLE001
            out = text
    if re.match(r"^\W*(?:(?:can|could) you\s+)?(?:please\s+)?remind me\b", out or "", _I):
        out = _BARE_DAY.sub(lambda m: f" on {m.group('d')}{m.group('t') or ''}", out)  # "order boxes friday" -> "... on friday"
    return out


def _plainly(text: str, apps: list[str] | None = None) -> str:
    t = (text or "").strip()
    if not t or len(t) > 300 or "\n" in t:
        return text
    t = re.sub(r"[\u2019\u2018]", "'", t)
    for rx, to in _RULES:
        m = rx.match(t)
        if m:
            out = re.sub(r"\s+", " ", m.expand(to)).strip()
            if to.startswith(("open ", "close ")) and "a" in m.groupdict() and apps is not None:
                said = re.sub(r"^(?:my|the)\s+", "", m.group("a").lower().strip())
                if said in ("music", "some music") and to.startswith("open "):
                    return "play some music"
                if said in ("music", "photos", "notes", "messages", "word", "calendar", "mail") and re.search(r"\bkill\b|\bend\b|\bsome\b", t, _I):
                    continue
                if not any(said == a.lower() or said in re.split(r"[^a-z0-9]+", a.lower()) for a in apps):
                    continue  # "i want to use less sugar": not an app
            return re.sub(r"\bat (tomorrow|tonight)\b", r"\1", out)
    m = _OPEN.match(t)
    if m and apps:
        v = m.group("v").lower()
        verb = v if v in _VERBS else next(iter(difflib.get_close_matches(v, _VERBS, n=1, cutoff=0.72)), "") if 3 <= len(v) <= 7 else ""
        known = any(m.group("a").lower() == a.lower() for a in apps)
        app = m.group("a") if known else _near_app(m.group("a"), apps)
        if verb and app and (v != verb or not known) and (v in _VERBS or v[0] == verb[0]):
            return f"{verb} {app}"
    return text


_EACH = re.compile(r"\b(?P<n>\d+(?:\.\d+)?|two|three|four|five|six|seven|eight|nine|ten|twelve|twenty)\s+(?P<u>(?:[a-z]+\s+){1,3})(?:at|for|x|that\s+cost|which\s+cost)\s+"
                   r"\$?\s*(?P<p>\d+(?:\.\d+)?)\s*(?:dollars?\s+|bucks\s+)?(?:each|apiece|per\s+\w+|an?\s+\w+)\b", _I)
_NUM = dict(two=2, three=3, four=4, five=5, six=6, seven=7, eight=8, nine=9, ten=10, twelve=12, twenty=20)


def each(text: str) -> str | None:
    """"if I sell 3 boxes at $36 each how much is that": one multiplication, always right. None when it asks for more."""
    t = text or ""
    ms = list(_EACH.finditer(t))
    if len(ms) != 1 or len(t.split()) > 24 or not re.search(r"\bhow much\b|\bwhat(?:'?s| is| do| would| will)\b|\btotal\b|\?\s*$", t, _I) \
            or re.search(r"%|percent|\btax\b|\bprofit\b|\bmargin\b|\bdiscount\b|\boff\b|\bwrite\b|\bplus\b|\band\s+\d|\bchange\b|\bleft\b|\bper month\b", t, _I):
        return None
    m = ms[0]
    if len(re.findall(r"\d+(?:\.\d+)?", t)) > 2:
        return None
    n, p = float(_NUM.get(m.group("n").lower()) or m.group("n")), float(m.group("p"))
    total = round(n * p, 2)
    show = lambda v: f"{v:,.2f}".rstrip("0").rstrip(".") if v == int(v) else f"{v:,.2f}"
    return f"{show(n)} {m.group('u').strip()} at ${show(p)} each comes to **${show(total)}**."


# ---- never claim what didn't happen --------------------------------------------------------------------------------
_CLAIM = re.compile(
    r"^\W*(?:(?:sure|okay|ok|of course|certainly|absolutely|got it|great|no problem|alright|sure thing|thanks?(?: you)?[^.!]{0,40})[\s,.!:\u2014-]+)*"
    r"(?:done\s*[:!.]\s*\S.{0,60}\b(?:closed|opened|open|sent|deleted|set|saved|scheduled|moved|turned|off|on)\b|"
    r"i(?:'ve| have)(?: just| now| already| successfully)? (?:closed|opened|sent|deleted|scheduled|booked|ordered|emailed|texted|messaged|called|posted|moved|removed|"
    r"uninstalled|cancell?ed|paid|bought|purchased|submitted|turned|set (?:a|an|your|the|up)|added (?:it|this|that|the)|created a (?:reminder|calendar|event|file|folder))\b|"
    r"i(?:'ll| will| am going to|'m going to) (?:now |just )?(?:ping|remind|text|email|call|message|notify|alert|contact|reach out|send|schedule|book|order|delete|post|let (?:him|her|them|\w+) know|"
    r"check with|follow up with|get back to you|look into (?:it|this) and)\b|"
    r"(?:your|the) (?:message|email|text|reminder|order|payment|post|meeting|appointment|files?|photos?) (?:has|have|is|was|are|were)(?: been| now| successfully)* "
    r"(?:sent|set|scheduled|placed|made|posted|booked|deleted|removed|created|cancell?ed)\b)", _I)
_WRITING = re.compile(r"\b(?:write|draft|reply|respond|word|rewrite|rephrase|shorter|longer|friendlier|professional|caption|post for|letter|script|message to|say to|tell (?:him|her|them)|"
                      r"what (?:do|should|can) i say|translate|fix (?:this|my)|proofread|summari[sz]e|pretend|practice|role ?play)\b", _I)


_ABOUT_MAIL = re.compile(r"\b(?:e?mails?|messages?|letters?|notes?|customers?|clients?|orders?|appl(?:y|icants?)|ads?|announce\w*|invite|invitation|apolog\w*|sorry|thank\w*|"
                         r"complain\w*|supplier|response|template|late|refund|invoice|quote|follow[- ]?up|shorter|longer|again|another|it|this|that)\b", _I)


def honest(asked: str, answer: str, acted: bool) -> str:
    """The answer, or a truthful one when it opens by claiming an action and nothing was done."""
    if acted or not answer or _WRITING.search(asked or ""):
        return answer
    made_up = re.match(r"^\W*Subject:", answer) and len((asked or "").split()) <= 12 and not _ABOUT_MAIL.search(asked or "")
    if made_up:
        return ("I'm not sure what you'd like me to do with that. I can write something, look something up, or do something on your Mac: "
                "tell me which, in a few words.")
    if not made_up and not _CLAIM.match(answer.strip()):
        return answer
    return ("I haven't done anything yet: I'm not sure what you'd like me to do, and I don't want to say something is done when it isn't. "
            "Try it as one short request, like \u201copen Slack\u201d, \u201cremind me to call the supplier at 3pm\u201d or \u201ctext Sam: running late\u201d.")
