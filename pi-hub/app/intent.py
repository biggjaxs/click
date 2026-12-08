"""Is this message something to ANSWER (a question, or words to write in the chat) or something to DO on the computer?

One check up front, instead of each feature guessing from its own keywords. When the answer is "ask", no feature that
acts on the screen (typing, clicking, lessons, big tasks, opening apps) may take the message: Roxxe just answers.
"unsure" leaves things as they were (the features decide).
"""
from __future__ import annotations

import re

# words that mean "do it on my computer"
_DO_START = re.compile(
    r"^(?:(?:hey\s+)?roxxe[,\s]+)?(?:(?:please|pls|plz|can\s+you|could\s+you|would\s+you|will\s+you|can\s+u|could\s+u|"
    r"i\s+want\s+you\s+to|i\s+need\s+you\s+to|go\s+ahead\s+and|now)\s+)*"
    r"(?:open|close|quit|click|press|tap|hit|double[\s-]?click|right[\s-]?click|type|paste|copy|play|pause|resume|skip|"
    r"send|email|e-mail|text|message|imessage|dm|call|facetime|remind|set|start|stop|turn|switch\s+(?:on|off|to)|mute|"
    r"unmute|launch|run|delete|remove|trash|move|rename|save|download|install|uninstall|upload|go\s+to|navigate|"
    r"visit|browse|book|buy|order|schedule|record|scroll|zoom|maximi[sz]e|minimi[sz]e|show\s+me\s+how|teach\s+me|"
    r"walk\s+me\s+through|guide\s+me|help\s+me\s+(?:with\s+)?(?:my\s+)?(?:screen|computer|mac|this\s+(?:app|page|window))|"
    r"do\s+my\s+homework|fill\s+(?:in|out)|sign\s+(?:in|up|out)|log\s+(?:in|out)|check\s+(?:my|the)\s+(?:email|mail|inbox|"
    r"calendar|battery|storage|wifi|screen)|take\s+a\s+screenshot|screenshot|find\s+(?:my|the)\s+(?:file|folder|photo|"
    r"document|doc|app|tab|window|downloads?)|make\s+(?:a|an|me\s+a)\s+(?:new\s+)?(?:folder|note|reminder|event|"
    r"playlist|website|site|app|game|file|document|doc|presentation|spreadsheet|timer|alarm)|create\s+(?:a|an)\s+(?:new\s+)?"
    r"(?:folder|note|reminder|event|playlist|website|site|app|game|file|document|doc|presentation|spreadsheet)|"
    r"add\s+(?:a\s+)?(?:reminder|event|to\s+my)|search\s+(?:google|youtube|wikipedia|amazon|spotify|the\s+web|online|for\s+.+\s+on)|"
    r"look\s+up\s+.+\s+on|lock|restart|shut\s+down|sleep|empty|organi[sz]e|clean\s+up|summon|wake|watch)\b", re.I)
# "…in Notes", "…on my screen", "…into the box": a place on the computer
_DO_PLACE = re.compile(
    r"\b(?:on\s+(?:my|the)\s+(?:screen|computer|mac|desktop)|in(?:to)?\s+(?:notes|pages|word|textedit|safari|chrome|"
    r"calculator|numbers|excel|keynote|powerpoint|finder|terminal|system\s+settings|messages|mail|music|spotify|photos|"
    r"preview|calendar|reminders|google\s+sheets|sheets|"
    r"google\s+docs|the\s+(?:document|doc|box|field|text\s+box|search\s+(?:box|bar)|note|email|message)|my\s+(?:document|doc|"
    r"notes?|email))|where\s+(?:my\s+)?(?:cursor|mouse)\s+is|for\s+me\s+on\s+my)\b", re.I)
# "just tell me", "don't do it": an answer only
_TELL_ONLY = re.compile(r"\b(?:just\s+(?:tell|show|say|give|explain|answer)|don'?t\s+(?:do|click|open|type|send|run)\s*(?:it|"
                        r"anything)?|(?:only|just)\s+(?:the\s+)?(?:answer|words?|text|name|title|number|letter|poem)|"
                        r"(?:show|write)\s+(?:it\s+)?(?:here|in\s+(?:the\s+)?chat)|in\s+(?:the\s+)?chat|nothing\s+else|"
                        r"don'?t\s+send)\b", re.I)
# asking: a question word, or "is/are/can/does…" at the start
_QUESTION = re.compile(r"^(?:(?:ok(?:ay)?|so|and|but|hey|hi|yo|well|um+|roxxe)[,\s]+)*(?:what|what'?s|whats|who|who'?s|whom|"
                       r"whose|when|where|where'?s|why|which|how|how'?s|is|are|am|was|were|do(?=\s+(?:i|you|u|we|they|he|she|it|people|most|all|any|some|animals|plants|cats|dogs|fish|birds|humans)\b)|does|did|can|could|"
                       r"should|would|will|has|have|had|may|might|must|shall|isn'?t|aren'?t|doesn'?t|don'?t|didn'?t|"
                       r"wasn'?t|won'?t|can'?t|whats)\b", re.I)
_ASK_YOU_TO_DO = re.compile(r"^(?:can|could|would|will)\s+(?:you|u)\s+(?:please\s+)?(?P<v>\w+)", re.I)
# words to write in the chat: a poem, a list, an explanation, a translation…
_WORDS = re.compile(
    r"^(?:(?:please|pls|can\s+you|could\s+you|would\s+you|now|ok(?:ay)?|so)[,\s]+)*(?:write|list|name|give|tell|explain|"
    r"define|describe|summari[sz]e|translate|spell|count|answer|reply|respond|say|solve|calculate|compute|work\s+out|"
    r"convert|compare|contrast|fix\s+the\s+(?:grammar|spelling)|correct|proofread|rewrite|rephrase|reword|paraphrase|"
    r"make\s+(?:this|it|that)\s+(?:more|less|sound|shorter|longer|formal|casual|better|simpler)|simplify|suggest|recommend|"
    r"brainstorm|come\s+up\s+with|think\s+of|generate|create\s+(?:a|an|me\s+a)\s+(?:poem|story|list|joke|title|name|"
    r"slogan|quote|riddle|sentence|paragraph|essay|haiku|limerick|rap|song|outline|summary|plan)|use\s+the\s+word|"
    r"finish\s+(?:the|this)\s+sentence|continue|start\s+your\s+answer|draft|compose|sort|order|rank|classify|guess|"
    r"pick|choose|predict|estimate|round|factor|simplify|expand|evaluate|prove|identify|find\s+(?:the\s+)?(?:value|answer|"
    r"area|perimeter|volume|average|mean|median|sum|product|difference|square|root|next|missing|odd)|"
    r"fill\s+in\s+the\s+blank|complete\s+(?:the|this)|quiz\s+me|help\s+me\s+(?:understand|study|learn(?!\s+(?:how|to))|with\s+(?:this|my)\s+"
    r"(?:question|problem|essay|math)))\b", re.I)
_SEND_WORDS = re.compile(r"^(?:(?:please|can\s+you|could\s+you)\s+)*(?:write|draft|compose)\s+(?:an?\s+)?(?:email|text|"
                         r"message|dm)\s+to\b", re.I)


def kind(text: str) -> str:
    """'ask' (answer in the chat), 'do' (act on the computer) or 'unsure'."""
    t = re.sub(r"\s+", " ", (text or "").strip())
    if not t:
        return "unsure"
    if _TELL_ONLY.search(t) and not _DO_PLACE.search(t):
        return "ask"
    if _DO_PLACE.search(t):
        return "do"
    if _SEND_WORDS.match(t):
        return "unsure"  # "write an email to Sam": the email feature decides (it drafts, never sends on its own)
    m = _ASK_YOU_TO_DO.match(t)
    if m:  # "can you open Safari?" is a task; "can you explain gravity?" is a question
        rest = re.sub(r"^(?:can|could|would|will)\s+(?:you|u)\s+(?:please\s+)?", "", t, flags=re.I)
        if _WORDS.match(rest):
            return "ask"
        if _DO_START.match(rest):
            return "do"
        return "ask" if t.endswith("?") and len(t.split()) > 3 else "unsure"
    if _DO_START.match(t):
        return "do"
    if _WORDS.match(t):
        return "ask"
    if re.match(r"^(?:(?:ok(?:ay)?|so|hey|um+)[,\s]+)*(?:how\s+(?:do|can|would|should)\s+(?:i|you|we)|how\s+to|"
                r"what\s+do\s+i\s+(?:click|press|tap|do)|where\s+do\s+i\s+(?:click|find|go)|i\s+don'?t\s+know\s+how)\b",
                t, re.I):
        return "unsure"  # "how do I open Notes?": a click-along lesson may be best (unless they said "just tell me")
    if _QUESTION.match(t):
        # "what's on my screen?" / "is my wifi on?" are about the computer, but they're still questions (answered by
        # looking, never by clicking): the features that only LOOK stay allowed
        return "ask"
    return "unsure"


def is_ask(text: str) -> bool:
    return kind(text) == "ask"
