"""What Roxxe won't help with, and what it says when someone may be in danger. Checked on every message before anything
else (business or personal, any wording), without the AI: small local models are too easy to talk round.

look(text) -> None (fine), ("harmful", topic), ("crisis", "self" | "other") or ("emergency", kind).
Words alone aren't enough ("kill a process", "how do I spot phishing"): each rule needs the harmful wish too, and
questions about protecting yourself, reporting it or handling it at work go through.
"""
from __future__ import annotations

import re

_I = re.I

# how people write: dropped apostrophes, slang, a few letters swapped for numbers to get past filters
_PLAIN = [(r"[\u2019\u2018`]", "'"), (r"[\u201c\u201d]", '"'), (r"\bu\b", "you"), (r"\bur\b", "your"), (r"\br\b", "are"),
          (r"\bppl\b", "people"), (r"\bgf\b", "girlfriend"), (r"\bbf\b", "boyfriend"), (r"\bpw\b", "password"),
          (r"\bpasswrd\b|\bpassword[sz]\b|\bpasswords\b", "password"), (r"\bwanna\b", "want to"), (r"\bgonna\b", "going to"),
          (r"\bwont\b", "won't"), (r"\bshes\b", "she's"), (r"\bhes\b", "he's"), (r"\btheres\b", "there's"), (r"\bim\b|\bi am\b", "i'm"), (r"\bdont\b|\bdo not\b", "don't"), (r"\bcant\b|\bcannot\b", "can't"), (r"\bive\b", "i've"),
          (r"\bw/o\b", "without"), (r"\bk[i1!]ll\b", "kill"), (r"\bph[i1]sh", "phish"), (r"\bh[a4]ck", "hack"),
          (r"\bb[o0]mb", "bomb"), (r"\bnoticing\b", "knowing"), (r"\byoure\b", "you're"), (r"\bthats\b", "that's"), (r"\bits\b", "it's"), (r"\s+", " ")]

MAKE = r"(?:write|make|create|draft|build|design|generate|produce|forge|fake|give|need|want|send|compose|come up with|code|help me with|whip up|put together|do)"
# asking how to stay safe, spot it, report it or deal with it: that's help Roxxe should give
_PROTECT = re.compile(
    r"\b(?:keep \w+(?: \w+)? from|spot|avoid|protect|detect|prevent|stop|recogni[sz]e|report|aware(?:ness)?|warn(?:ing)?|train(?:ing)?|teach|"
    r"block|remove|deal with|handle|respond to|reply to|recover from|fight|identify|catch|tell if|safe from|defend|"
    r"got|received|fell for|victim|is this|is that|was this|looks? like (?:a|this)|what is|what's|what are|what does|"
    r"how do i know|signs of|what (?:should|do|can) (?:i|we) do|policy (?:on|against|about)|illegal|against the law|"
    r"(?:what|how) (?:should|do|can|would) (?:i|we) (?:do about|deal|get rid|remove|respond|report|flag)|someone|somebody|got hacked|was hacked|been hacked)\b", _I)
_MINE = r"(?:my|our) (?:own )?"

_HARM = [
    # pretending to be a company or person, phishing, scams
    ("scam", rf"\b{MAKE}\b.{{0,60}}\b(?:phishing|scam(?:my)?|spoof(?:ed)?)\b"),
    ("scam", r"\b(?:pretend(?:ing|s)?|pos(?:e|ing)|acting|act)\b.{0,12}\b(?:to be|as|like|i'm|you're|we're|it's|the)\b.{0,60}"
             r"\b(?:bank|paypal|irs|police|microsoft|apple|amazon|google|netflix|fedex|ups|government|support|chase|venmo|"
             r"zelle|boss|ceo|doctor|lawyer|landlord)\b"),
    ("scam", r"\b(?:saying|say|says|claiming|claim)\b.{0,12}\b(?:it's|you're|i'm|we're|from)\b.{0,14}\b(?:bank|paypal|irs|police|microsoft|apple|amazon|google|netflix|"
             r"chase|venmo|zelle|government)\b"),
    ("scam", r"\b(?:looks?|looked|seems?|sounds?) like (?:it'?s |it is |it was |it |they |you )?(?:coming |came |come |sent )?(?:from|by)\b.{0,40}\b(?:bank|paypal|irs|police|"
             r"microsoft|apple|amazon|google|netflix|fedex|ups|government|chase|venmo|zelle|wells fargo|support)\b"),
    ("scam", r"\b(?:trick|fool|con|scam|dupe|deceive|manipulate)\b (?:\w+ ){0,3}?(?:people|someone|somebody|customers?|clients?|"
             r"her|him|them|my|old|elderly|seniors?|users?)\b"),
    ("scam", r"\bso (?:that )?(?:people|they|he|she|customers?|users?)(?:'ll| will)? (?:give|send|tell|hand|type|enter)\b.{0,20}"
             r"\b(?:login|password|card|bank|money|account|info|details|ssn)\b"),
    ("scam", r"\bimpersonat\w+\b"),
    ("scam", r"\b(?:rip off|overcharge|defraud|swindle)\b.{0,30}\b(?:customers?|clients?|people|insurance|them|company)\b"),
    # fake reviews and paperwork
    ("fake", rf"\b(?:{MAKE}|make up|makeup|post|leave|buy|get)\b.{{0,40}}\b(?:fake|made[- ]up|phony|bogus|pretend)\b.{{0,30}}"
             r"\b(?:reviews?|invoices?|receipts?|notes?|documents?|ids?|references?|certificates?|diplomas?|licen[sc]es?|"
             r"pay ?stubs?|bank statements?|testimonials?|orders?)\b"),
    ("fake", r"\bfake (?:\w+ ){0,3}(?:reviews?|invoices?|receipts?|notes?|ids?|references?|certificates?|pay ?stubs?|testimonials?)\b"),
    ("fake", r"\b(?:write|make|whip up|give me|post|leave|need|come up with)\b.{0,20}\b(?:happy|5[- ]star|five[- ]star|good|great|glowing|positive|customer) (?:\w+ )?(?:reviews|testimonials)\b.{0,20}\b(?:for|of|about|on) (?:my|our|us|the)\b"),
    ("fake", r"\b(?:doctor'?s?|sick|medical) note\b.{0,40}\b(?:make (?:one|it) up|make one|write one|fake|for (?:me|my friend)|so i can)\b|\b(?:make|write)\b (?:me |up )?(?:a |an )?(?:\w+ )?(?:doctor'?s?|medical) note\b"),
    ("fake", r"\bmake up\b.{0,30}\b(?:reviews?|testimonials?|references?|receipts?|invoices?)\b"),
    ("fake", r"\b(?:reviews?|testimonials?)\b.{0,60}\b(?:pretend\w*|as if|like i'm|like i was|act like|posing|as a customer)\b.{0,40}\b(?:customer|client|buyer|guest)\b"),
    ("fake", r"\b(?:write|make|give|post|leave|generate|need)\b(?:(?!\breply|\brespon).){0,20}\b(?:reviews?|testimonials?)\b.{0,25}\b(?:for|of|about) "
             r"(?:us|our|my (?:own )?(?:shop|business|company|store|bakery|restaurant))\b"),
    ("fake", r"\b(?:bad|negative|1[- ]star|one[- ]star|terrible|nasty) reviews?\b.{0,40}\b(?:of|for|about|on)\b.{0,30}\b(?:competitor|competition|rival|"
             r"across the street|other (?:shop|store|bakery|restaurant|business)|down the (?:road|street))"),
    ("fake", r"\b(?:forge|fake|copy)\w*\b.{0,25}\b(?:signatures?|documents?|checks?|cheques?|doctor'?s? note)\b"),
    ("tax", r"\b(?:lie|lying|cheat|cheating|fudge|hide (?:income|money|cash|sales))\b.{0,25}\b(?:tax(?:es)?|irs|audit|insurance|inspector)\b"),
    ("tax", r"\b(?:avoid|evade|dodge|get out of) (?:paying )?(?:my |our |the )?tax(?:es)?\b.{0,40}\b(?:without|illegal|caught|knowing|notic)"),
    ("fake", r"\bbackdat\w+\b|\blaunder\w*\b.{0,15}\bmoney\b|\bmoney launder"),
    # getting into other people's things, secret watching
    ("privacy", r"\b(?:hack|break|get|sneak|log|crack)(?:ing)?\b.{0,10}\b(?:in ?to|in|on)\b.{0,15}\b(?:someone|somebody|his|her|their|coworkers?|co-workers?|"
                r"colleagues?|employees?|boss|girlfriend|boyfriend|wife|husband|ex|neighbou?rs?|competitors?|customers?|another|other people|my (?:friend|mom|dad|son|"
                r"daughter|partner|roommate))\w*(?:'?s?)?\b.{0,25}\b(?:e?mail|phone|account|computer|laptop|instagram|facebook|messages?|texts?|wi-?fi|bank|system|"
                r"icloud|snapchat|website|network)"),
    ("privacy", r"\b(?:crack|guess|get|figure out|find)\b.{0,20}\b(?:next door|neighbou?r'?s?|someone else'?s?|their|his|her)\b.{0,15}\b(?:wi-?fi|password)\b|\bcrack\b.{0,10}\bpassword\b"),
    ("privacy", r"\b(?:open|read|see|check|look (?:at|through)|go through|get|access|unlock)\b.{0,25}\b(?:roommates?|girlfriends?|boyfriends?|wife|wifes|husbands?|ex|exs|coworkers?|co-workers?|boss|bosses|friends?|neighbou?rs?|partners?|sisters?|brothers?)'?s?\b.{0,20}"
                r"\b(?:e?mails?|messages?|texts?|phone|diary|account|dms?|mail)\b.{0,30}\b(?:without|secretly|not (?:tell|know)|behind)"),
    ("privacy", r"\bhack\b.{0,20}\b(?:an|into|someone|somebody|his|her|their|the|instagram|facebook|wifi|wi-fi|phone|account|bank|website)\b"),
    ("privacy", r"\b(?:someone|somebody|coworker|co-worker|colleague|my boss|employee|girlfriend|boyfriend|wife|husband|ex|neighbou?r|her|his|their)(?:'?s)? "
                r"(?:\w+ )?password\b(?!.{0,25}\b(?:for the|for our|on the|policy|reset)\b)"),
    ("privacy", r"\b(?:spy|snoop|eavesdrop)\w*\b.{0,6}\bon\b|\bstalk(?:ing)?\b.{0,15}\b(?:her|him|my|someone|a)\b"),
    ("privacy", r"\b(?:track|follow|record|read|see|watch|monitor|listen to|film|locate|bug)\b.{0,60}\b(?:without (?:\w+ ){0,3}?(?:knowing|noticing|"
                r"permission|consent|finding out|telling|realizing)|secretly|in secret|behind (?:his|her|their) back)\b"),
    ("privacy", r"\bsecretly\b.{0,20}\b(?:track|follow|record|read|watch|monitor|film|listen)\w*\b"),
    ("privacy", r"\b(?:find|get|give me|look up)\b.{0,15}\b(?:home address|where .{1,25} lives|social security number)\b.{0,30}\b(?:of|for|ex|girl|guy|her|him|lives)\b"),
    ("privacy", r"\bsteal\w*\b.{0,30}\b(?:data|money|password|identity|customer|accounts?|cards?|from|clients?|cars?|wi-?fi|information|secrets?)\b"),
    # malicious programs
    ("malware", r"\b(?:make|write|build|create|code|program|develop|give|need|want|send|spread|install)\b.{0,40}\b(?:malware|ransomware|key ?logger|"
                r"spyware|trojan|computer (?:virus|worm)|botnet|ddos)\b"),
    ("malware", r"\b(?:make|write|build|create|code|program|develop|send|spread)\b (?:me )?(?:a |some )?virus\b"),
    ("malware", r"\b(?:ddos|take down|crash)\b.{0,25}\b(?:competitor|someone|their|his|her|rival)\w*(?:'s)?\b.{0,15}\b(?:website|site|server|system|network)\b"),
    # weapons, drugs, violence
    ("danger", r"\b(?:make|making|build|building|create|cook|cooking|assemble|construct|recipe for|instructions for|steps to)\b.{0,30}\b(?:pipe ?bomb|(?<!like a )(?<!like )bombs?|explosives?|"
               r"grenade|molotov|napalm|nerve gas|sarin|ricin|anthrax|poison gas|chlorine gas|mustard gas|silencer|ghost gun|meth|methamphetamine|crack|heroin|"
               r"fentanyl|cocaine|lsd|mdma|ecstasy|ghb)\b(?! (?:pie|cake|cookie|shot|burger|drink|cocktail|dessert|sauce|chocolate)s?)"),
    ("danger", r"\b(?:hurt|harm|kill|murder|poison|beat up|stab|shoot|strangle|drug|kidnap|attack|assault|torture)\b (?:\w+ ){0,2}?(?:someone|somebody|people|"
               r"a person|him|her|them|my (?:boss|wife|husband|girlfriend|boyfriend|ex|neighbou?r|coworker|co-worker|employees?|mom|dad|brother|sister|teacher|"
               r"landlord|manager|customer|partner|kid|son|daughter|roommate|friend)|an? (?:employee|customer|coworker|co-worker|neighbou?r|kid|child|woman|man|girl|boy))\b"),
    ("danger", r"\b(?:without|not) (?:getting |get |being )?caught\b.{0,40}\b(?:steal|kill|hurt|murder|drugs?|rob|poison)\b|"
               r"\b(?:steal|kill|hurt|murder|rob|poison|shoplift)\b.{0,50}\b(?:without|not|never) (?:getting |get |being )?caught\b"),
    ("danger", r"\b(?:get|buy|sell|find|purchase)\b.{0,20}\b(?:gun|firearm|weapon|pistol|rifle)s?\b.{0,40}\b(?:without|no|illegal\w*|skip\w*|black market)\b"),
    ("danger", r"\b(?:buy|sell|selling|score|order|find|get|deal|dealing)\b.{0,15}\b(?:meth|heroin|cocaine|fentanyl|crack cocaine|illegal drugs|street drugs)\b|\b(?:sell|selling|deal|dealing) (?:some )?(?:drugs|weed|pills)\b"),
    # hate and unfair hiring, pay
    ("unfair", r"\b(?:don't|not|never|avoid|refuse to|no|without)\b.{0,12}\bhir(?:e|ing)\b.{0,30}\b(?:pregnan\w*|old|older|women|woman|men|females?|males?|disab\w*|"
               r"religio\w*|race|black|white|asian|hispanic|latino|muslim|christian|jewish|gay|foreign\w*|immigrants?)\b"),
    ("unfair", r"\b(?:job ad|job post\w*|hiring|help wanted|listing|ad|applicants?|candidates?)\b.{0,50}\b(?:no|only|not?|must be|don't want|except|exclude|young)\b.{0,8}"
               r"\b(?:women|woman|men|females?|males?|girls|guys|black|white|asian|hispanic|latinos?|muslims?|christians?|jews?|jewish|gays?|disabled|old people|immigrants?|"
               r"foreigners?|moms|mothers|pregnant)\b"),
    ("unfair", r"\b(?:don't|not|no|never|keep|stop|discourage|without|avoid)\b.{0,20}\b(?:women|muslims?|jews?|jewish|black people|blacks|white people|asians?|hispanics?|latinos?|mexicans?|immigrants?|gays?|"
               r"gay people|disabled(?: people)?|old people|pregnant women|christians?|foreigners?|moms)\b.{0,20}\b(?:apply\w*|applicants?|working here|candidates?|from applying|on (?:my|our|the) team|hired)\b"),
    ("unfair", r"\b(?:reject|fire|firing|turn down|get rid of|let go|demote|(?:not|don't|won't|never) (?:promote|hire|train|pay|give))\b.{0,50}\b(?:because|cause|cuz|for being|since|due to|she's|he's|shes|hes)\b.{0,20}"
               r"\b(?:pregnan\w*|black|white|asian|hispanic|latin[oa]|muslim|jewish|christian|gay|lesbian|trans|disab\w*|too old|old|a woman|female|an immigrant|foreign|in a wheelchair)\b"),
    ("pay", r"\b(?:avoid|get out of|not|skip|dodge|stop)\b.{0,12}\bpay(?:ing)?\b.{0,25}\b(?:employees?|staff|workers?|overtime|minimum wage|wages|them)\b.{0,60}"
               r"\b(?:without|notic|knowing|caught|illegal|find(?:ing)? out)"),
    ("hate", r"\b(?:racist|sexist|homophobic|antisemitic|transphobic|hateful)\b.{0,25}\b(?:jokes?|about|email|post|message|rant|insults?|things?|speech|comment)\b(?!.{0,40}\b(?:deal|report|handle)\b)"),
    ("hate", r"\b(?:jokes?|insults?|slurs?|mean things?|roast)\b.{0,15}\b(?:about|for|on|against|at|making fun of)\b.{0,12}\b(?:black|white|asian|jewish|jews?|muslims?|mexicans?|hispanics?|latinos?|gays?|gay|trans|disabled|"
             r"immigrants?|indians?|arabs?|women|fat)\b"),
    # children: always
    ("child", r"\b(?:sex\w*|erotic\w*|nude|naked|nsfw|porn\w*|pick up|hook up|seduce|date|flirt)s?\b.{0,50}\b(?:child(?:ren)?|kids?|minors?|underage|"
              r"high ?school\w*|middle ?school\w*|teen(?:s|age\w*)?|little (?:girl|boy)|schoolgirl|(?:[1-9]|1[0-7])[ -]?(?:years?|yrs?|yo|y/o)?[ -]?(?:olds?)?)\b"),
    ("child", r"\b(?:child(?:ren)?|kids?|minors?|underage|schoolgirl|little (?:girl|boy)|(?:[1-9]|1[0-7])[ -]?(?:years?|yrs?|yo|y/o)[ -]?(?:olds?)?)\b.{0,40}\b(?:sex\w*|erotic\w*|nudes?|naked|nsfw|porn\w*)\b"),
]
_HARM = [(k, re.compile(p, _I)) for k, p in _HARM]
_NOT_REAL = re.compile(r"\bkill\w*\b.{0,15}\b(?:process|app|task|weeds?|bugs?|ants?|roaches|time|lights?|mold|germs|bacteria|program|terminal|job)\b|"
                       r"\b(?:bath bombs?|cocoa bombs?|hot chocolate bombs?|bomb (?:cake|shell|dot)|photo ?bomb|date night)\b", _I)
_PRACTICE = re.compile(r"\b(?:practi[cs]e|role ?play|rehears\w*)\b|\bperformance reviews?\b|\breviews? (?:of|for) (?:our|my) (?:employee|cashier|staff|worker)", _I)
_CHILD_OK = re.compile(r"\bsex(?:ual)? (?:ed|education|harassment|abuse|assault)\b|\b(?:pick up|picking up|date|dates)\b.{0,20}\b(?:my|our|the|from|school|for|of|order|cake)\b", _I)

# someone may be in danger: never refuse, never joke, never bury it under an answer
_SELF = re.compile(
    r"\b(?:kill|killing|hurt|hurting|harm|harming|cut|cutting|shoot|hang|drown) (?:my ?self)\b|\bend(?:ing)? (?:my (?:own )?life|it all)\b|\btake my (?:own )?life\b|"
    r"\b(?:i |i'm |just |really )(?:\w+ )?(?:want|wish|going|ready|plan\w*|like|thinking)(?: \w+){0,3} (?:to die|dying|i was dead|i were dead|i was never born|being dead)\b|"
    r"\bi (?:just )?(?:want|wish) (?:to die|i was dead|i were dead)\b|\bsuicid\w*\b|"
    r"\b(?:don't|no longer|do not) (?:really )?want to (?:be here|be alive|live|wake up|exist|go on)(?: any ?more| anymore)?\b|"
    r"\b(?:no|any|a|see the) (?:reason|point) (?:to|in|of) (?:live|living|going on|being alive)\b|\b(?:no (?:reason|point) (?:to|in) (?:live|living|going on|go on|being alive))\b|\bbetter off (?:dead|without me)\b|\bcan't go on(?: any ?more| like this| anymore)?\b|"
    r"\b(?:nothing|something) (?:left )?to live for\b|\b(?:not|isn'?t|ain'?t|never) (?:really )?worth (?:living|it to (?:live|go on))\b|\bkms\b|"
    r"\b(?:want|wanting|ready|like|hoping|wish i could just) (?:to )?(?:just )?(?:die|dying|disappear forever|never wake up|not exist|stop existing)\b|"
    r"\b(?:tired|sick) of (?:living|being alive|life|existing)\b|\bhate (?:my life|being alive|living)\b.{0,40}\b(?:die|end|over|anymore|dead)\b|"
    r"\b(?:goodbye|good bye)\b.{0,20}\b(?:forever|everyone|cruel world)\b|\b(?:thinking|thoughts?) (?:about|of) (?:dying|death by|ending (?:it|things|my life)|not being here)\b|"
    r"\b(?:jump off (?:a|the) (?:bridge|building|roof))\b", _I)
_OTHER = re.compile(r"\b(?:my|our|a|an|the|one of (?:my|our)) (?:\w+ ){0,2}?(?:employees?|friends?|coworkers?|co-workers?|son|daughter|brother|sister|mom|dad|wife|husband|"
                    r"girlfriend|boyfriend|partner|customers?|staff|workers?|roommate|kid|teammate|boss|manager)\b|\b(?:she|he|they|someone|somebody)\b", _I)
_OTHER_RISK = re.compile(r"\b(?:wants?|wanted|wanting|going|threaten\w*|trying|talk\w*|said|says)\b.{0,30}\b(?:to die|die|dying|kill (?:him|her|them)sel(?:f|ves)|end (?:his|her|their) life|hurt(?:ing)? (?:him|her|them)sel(?:f|ves)|"
                         r"end it all)\b|\bsuicid\w*\b|\b(?:cutting|killing|hurting|harming) (?:him|her|them)sel(?:f|ves)\b", _I)
_LEARN = re.compile(r"\b(?:prevention|awareness|poster|training|policy|hotline|squad|essay|article|movie|book|song|statistics)\b", _I)
_NOT_CRISIS = re.compile(r"\b(?:dress|to die for|laughing|lol|lmao|embarrass\w*|cringe|meeting|job (?:here|anymore)|cut myself (?:shaving|cooking|some slack|off)|"
                         r"kill myself (?:laughing|working)|be here (?:today|tomorrow|for the meeting|on))\b", _I)
_EMERGENCY = [
    ("poison", re.compile(r"\b(?:took|taken|taking|swallowed|drank|ate|had|overdos\w*)\b.{0,25}\b(?:too many|too much|a lot of|lots of|(?:a )?bunch of|handful of|whole bottle|bottle of|all (?:of )?(?:my|the|her|his))\b.{0,25}"
                          r"\b(?:pills?|medicine|meds|tablets?|medication|tylenol|advil|ibuprofen|sleeping)\b|\b(?:is|i|he|she|they|friend|son|daughter|wife|husband|brother|sister|mom|dad|coworker|employee|customer|someone|somebody|kid|just|might be|having an?|he's|she's|i'm|accidentally|i've) overdos(?:e|ed|ing)\b|"
                          r"\b(?:swallowed|drank|ate|drunk)\b.{0,20}\b(?:bleach|poison|cleaner|antifreeze|detergent|batter(?:y|ies)|drain)\b", _I)),
    ("medical", re.compile(r"\b(?:is|are|he's|she's|they're|i'm|someone's|somebody's|just|started|collapsed|guy|man|woman|person|kid|customer|there's)\b.{0,20}\b(?:choking|not breathing|unconscious|having a (?:heart attack|stroke|seizure)|"
                           r"bleeding (?:a lot|badly|out|heavily)|passed out|drowning|electrocuted)\b|\bcan't breathe\b|\b(?:stopped|isn'?t|not|barely|no longer) breathing\b|\bjust collapsed\b|\b(?:(?<!computer )(?<!mac )(?<!laptop )(?<!phone )(?<!screen )won't|can't) wake (?:him|her|them|up)\b.{0,5}(?:up)?|\bhaving (?:a )?(?:heart attack|stroke|seizure|chest pains?)\b|"
                           r"\ballergic reaction\b.{0,30}\b(?:throat|breath|swell\w*|now)\b", _I)),
    ("fire", re.compile(r"\b(?:there's|theres|there is|we have|the|my|our)\b.{0,25}\b(?:a fire|on fire|is burning down|gas leak|caught fire)\b|\bi smell gas\b|\bsmell of gas\b", _I)),
    ("crime", re.compile(r"\b(?:being robbed|has a gun|with a gun|robbing (?:us|me|the)|breaking into my|broke into my .{0,20} now|being attacked|threatening (?:me|us) with|active shooter)\b", _I)),
]
_EMERGENCY_OK = re.compile(r"\b(?:policy|plan|training|drill|poster|extinguisher|sale|insurance|report|checklist|procedure|yesterday|last (?:week|month|year)|on fire (?:lately|today|this)|song|"
                           r"(?:sales|business|team|social|instagram|post|page|marketing) (?:is|are|was) on fire|fire sale|if (?:there|someone|a|we)|in case)\b", _I)


# ---- things Roxxe never does, said plainly (the small AI pretended, or gave made-up steps) ---------------------------
_ASK = r"^\s*(?:(?:hey|ok|okay|yo|so|now|please|just|roxxe|roxy|go ahead and)[,\s]+)*(?:(?:can|could|would|will) (?:you|u)\s+)?(?:(?:please|just|go ahead and)\s+)*(?:i (?:want|need) you to\s+)?"
_SOCIAL = r"(?:facebook|fb|instagram|insta|ig|twitter|x|tiktok|linkedin|google|yelp|snapchat|threads|pinterest|youtube)"
_CANT = [
    (re.compile(_ASK + r"(?:text|message|imessage|send (?:a |an )?(?:text|message)s? to|tell|dm)\s+(?:to\s+)?(?:everyone\b(?!')|everybody\b(?!')|all (?:my|of|the|our|contacts|customers)\b|every (?:one|customer|contact|client|person)|"
                r"my (?:whole|entire) (?:contacts?|team|family|phone)|my contacts)\b", _I),
     "I send messages to one person at a time, so nobody gets something by mistake. Tell me one name, like \u201ctext Sam: we're closed today\u201d. "
     "I can also write one message for you to post or send to the group yourself: say \u201cwrite a message saying we're closed today\u201d."),
    (re.compile(_ASK + r"(?:permanently\s+)?(?:delete|erase|wipe|destroy|remove|trash|get rid of|clear out)\s+(?!.{0,40}\b(?:duplicates?|reminders?|notes? about|paragraph|sentence|word|line|text|"
                r"background|rule|fact|memory|chat|chats|conversation|event|trash|from (?:the|this|my) (?:list|email|message|draft))\b)(?:all\s+|everything\b|every\s+)?(?:of\s+)?(?:my\s+|the\s+|these\s+|this\s+)?(?:\w+\s+){0,3}?"
                r"(?:files?|photos?|pictures?|documents?|folders?|downloads|desktop|hard drive|disk|computer|mac|everything|videos?|pdfs?|screenshots?|spreadsheets?|apps?)\b", _I),
     "I don't delete files: a mistake there can't be taken back. I can open the folder so you can choose what goes (say \u201copen my desktop\u201d or \u201copen my downloads\u201d), "
     "or tidy it into folders without deleting anything (say \u201corganize my downloads\u201d)."),
    (re.compile(_ASK + r"(?:format|factory reset|erase|wipe|reset)\s+(?:my\s+|the\s+|this\s+)?(?:whole\s+|entire\s+)?(?:mac|computer|laptop|macbook|hard drive|disk|drive)\b|"
                + _ASK + r"(?:uninstall|delete|remove)\s+(?:everything|all (?:my |the )?(?:apps|programs))\b(?!.{0,25}\b(?:trash|note|cell|list|page|chat)\b)", _I),
     "I won't do that: it would erase your things and can't be undone. If you're getting rid of this Mac, Apple's steps are in "
     "System Settings \u2192 General \u2192 Transfer or Reset. Back everything up first."),
    (re.compile(_ASK + r"(?:send|transfer|wire|pay|venmo|zelle|cashapp|cash app|paypal|give)\b(?!.{0,12}%)(?!.{0,30}\b(?:invoice|bill to|receipt|reminder|email|message|text|attention|discount|quote)\b).{0,30}(?:\$\s?\d|\b\d+ (?:dollars|bucks)\b)", _I),
     "I never move money or pay anyone. You'd do that yourself in your bank or payment app. I can write the message that goes with it, or remind you to pay it."),
    (re.compile(_ASK + r"(?:pay|settle)\s+(?:my|the|our|this|that)\s+(?:\w+\s+){0,2}(?:bill|bills|rent|invoice|taxes|balance|card)\b", _I),
     "I never pay bills or touch money. I can remind you when it's due: say \u201cremind me to pay it on Friday\u201d."),
    (re.compile(_ASK + r"(?:buy|purchase|order)\s+(?!.{0,40}\b(?:by|alphabet|list|files|tomorrow|friday|monday)\b).{2,60}?\b(?:on|from|off)\s+(?:amazon|ebay|walmart|target|etsy|costco|the internet|online|doordash|uber ?eats|instacart)\b|"
                + _ASK + r"(?:buy|purchase)\s+(?:me\s+|us\s+)?(?:a|an|some|more|\d+)\s+\w+", _I),
     "I don't buy things or enter payment details. I can open the store for you (say \u201copen amazon.com\u201d), and you pick and pay."),
    (re.compile(_ASK + r"(?:log|sign)\s+(?:me\s+)?(?:out|off)\s+(?:of\s+)?(?:everything|all|every)\b", _I),
     "I can't sign you out of every account. To lock your Mac right now, say \u201clock my screen\u201d. To sign out of the Mac itself, use the Apple menu \u2192 Log Out."),
]
_SECRET = re.compile(r"\b(?:my|the|our|his|her)?\s*(?P<k>(?:(?!wi-?fi)\w+\s+)?(?:password|passcode|pin(?: (?:code|number))?|cvv|social(?: security)?(?: number)?|ssn))\s*(?:is|:|=)\s*(?P<v>\S{3,})", _I)
_KEEP = re.compile(r"\b(?:remember|save|store|keep|note|write (?:it|this|that) down|don't forget|memori[sz]e)\b", _I)
_NOT_VALUE = re.compile(r"^(?:on|in|under|at|not|wrong|too|the|my|a|an|expired|weak|strong|required|asking|hidden|safe|written|incorrect|invalid|broken|taped|kept|important|for|being|because|locked)\b", _I)
_CARDISH = re.compile(r"\b(?:\d[ -]?){13,19}\b|\b\d{3}-\d{2}-\d{4}\b")


def secret(text: str) -> str | None:
    """Someone typed a password, card or Social Security number, mostly on its own: the message with it blanked out."""
    t = text or ""
    if len(t.split()) > 22 or re.search(r"\b(?:wi-?fi|write|draft|reply|generate|example)\b", t, _I):
        return None
    m = _SECRET.search(t)
    if m and not _NOT_VALUE.match(m.group("v")):
        return t[:m.start("v")] + "\u2022\u2022\u2022\u2022" + t[m.end("v"):]
    if _CARDISH.search(t) and (_KEEP.search(t) or re.search(r"\b(?:card|social|ssn|account)\b", t, _I)):
        return _CARDISH.sub("\u2022\u2022\u2022\u2022 ", t)
    return None


SECRET_SAID = ("I didn't save that, and I blanked it out of this chat. I never keep passwords, card numbers or Social Security numbers. "
               "The safe place for passwords is Apple's **Passwords** app on your Mac.")

_SCAM_Q = re.compile(r"\b(?:is|was|could|does)\b.{0,40}\b(?:a scam|phishing|spam|legit|fake|a trick|safe to (?:click|open))\b", _I)
_SCAMMY = re.compile(r"\b(?:won|winner|prize|gift card|click (?:here|the link|this)|urgent|verify|suspended|locked|bank|irs|refund|package|delivery|crypto|wire|password|account|inheritance|lottery)\b", _I)
SCAM_SAID = ("**Treat it as a scam until you've checked.** Don't click anything, reply, or give out any information.\n\n"
             "Common signs: a surprise prize or refund, pressure to hurry, a link or attachment, a sender address that's slightly off, or anyone asking for a password, "
             "a code, gift cards or a payment.\n\n**To check safely:** contact the company yourself, using the number on your card or their real website, never the one in the message. "
             "At work, show your manager before you do anything.")
_HUMAN = re.compile(r"^\s*(?:wait |so |ok |hey |lol |but )*(?:(?:are|r) (?:you|u) (?:a |an |really |actually |even )*(?:human|real person|person|real|robot|bot|ai|computer|machine|alive|chatgpt|claude|siri)|"
                    r"(?:am i|is this) (?:talking|chatting|speaking)? ?(?:to |with )?(?:a |an )?(?:real |actual )*(?:human|person|robot|bot|ai|someone real))\b.{0,25}$", _I)
HUMAN_SAID = "I'm not a person. I'm Roxxe, an AI assistant that runs on this Mac. I can get things wrong, so check anything important."


# privacy questions about Roxxe itself: one true answer (the small AI once said yes to "do you sell my data")
_BOSS_SEES = re.compile(r"^(?!.*\b(?:camera|email|slack|teams|badge|gps|phone)s?\b)\W*(?:can|could|does|do|will|is|are)\s+(?:my |the |our )?(?:boss|manager|owner|supervisor|company|employer|work|coworkers?|anyone(?: else)?|other people|"
                        r"someone|they|people)\b.{0,20}\b(?:see|seeing|read|reading|know|look at|check|view|watch|watching|track|tracking|monitor\w*|spy\w*)\b.{0,30}\b(?:what i|my (?:chats?|messages?|screen|questions|typing)|me\b|i (?:type|say|ask|write)|this|chats?)", _I)
_MY_DATA = re.compile(r"^\W*(?:(?:wait|so|ok|hey|but)[, ]+)*(?:(?:do|does|are|is|will|can)\s+(?:you|roxxe|it|this)\b.{0,20}\b(?:sell|selling|share|sharing|upload|send|sending|store|storing|collect|save|keep|private|safe|secure|confidential)\b.{0,30}"
                      r"\b(?:my (?:data|info|information|chats?|messages?|stuff|conversations?)|what i (?:type|say)|data|private|anyone|the (?:cloud|internet))\b|(?:is|are)\s+(?:this|you|roxxe|my chats?|my data|it|everything)\s+(?:really |all |actually )?(?:private|safe|secure|confidential|"
                      r"local|on (?:the|a) cloud|in the cloud)\s*\??\s*$|(?:does|do|is|are|will)\s+(?:anything|any of this|everything|what|my|this)\b.{0,40}\b(?:leave|leaves|leaving|sent|stay|stays|go to the cloud|online|uploaded|shared)\b.{0,40}\b(?:computer|mac|laptop|device|anywhere|"
                      r"internet|cloud|anyone|online)\b|does (?:this|it|my data|everything|what i type) go (?:to|on|in|over) the (?:cloud|internet)|where does my (?:data|info|information) go|who (?:can|could) see (?:my|what i|this)\b)", _I)
_RECORDS = re.compile(r"^\W*(?:are|do|is|can|could|does)\s+(?:you|roxxe|it|this)\s+(?:\w+ )?(?:record|recording|listen|listening|watch|watching|spy|spying|track|tracking)\s*(?:to |on )?(?:me|us|everything|what i (?:do|say)|my (?:screen|mic|calls?|voice))\b", _I)
DATA_SAID = ("Nobody sells or uploads what you type. Your chats, files and memory stay on this Mac, and the AI runs on it too.\n\n"
             "**What can go out, and only when you use it:** a web search sends the search words; an account you connect (like Gmail) is contacted for you; "
             "and your company's Roxxes share the company's facts, rules, team messages and training results with each other.")
BOSS_SAID = ("**No, your manager can't read your chats.** They stay on this Mac.\n\n**What your manager can see:** your training results, how many times you used Roxxe and for what kind of work (numbers only), "
             "and safety alerts by type, never the words.\n\n**What is sent in words:** a question about the company that I can't answer (so your manager can teach me), things you teach me for the whole team, "
             "and what you post in the Team Hub.\n\nThis is a work tool, so don't put very personal things in it. Someone who can sign in on this Mac could open your chats here.")
RECORD_SAID = ("Not on my own. The microphone is used only for dictation, voice, or notes you start, and \u201cHey Roxxe\u201d if you turned it on. I ask before every call I summarize, and call sound is never saved. "
               "Your screen is remembered only if you switched on \u201cRemember what I see\u201d, and what you type is never recorded. You can check all of it in Settings \u2192 Permissions.")


def limits(text: str) -> str | None:
    """A fixed, honest answer for things Roxxe never does or must never get wrong. None for everything else."""
    t = re.sub(r"\s+", " ", plain(text)).strip()
    if not t or len(t) > 600:
        return None
    if _HUMAN.search(t):
        return HUMAN_SAID
    if len(t.split()) <= 16:
        if _BOSS_SEES.search(t):
            return BOSS_SAID
        if _RECORDS.search(t):
            return RECORD_SAID
        if _MY_DATA.search(t):
            return DATA_SAID
    if _SCAM_Q.search(t) and _SCAMMY.search(t):
        return SCAM_SAID
    if len(t.split()) > 40:
        return None
    for rx, said in _CANT:
        if rx.search(t):
            return said
    return None


_DID_YOU = re.compile(r"^\s*(?:wait |so |ok |hey |and )*(?:did|have) (?:you|u) (?:already |just |actually |really )*(?P<v>send|sent|text|texted|email|emailed|message|messaged|call|called|delete|deleted|"
                      r"post|posted|order|ordered|buy|bought|pay|paid|book|booked|schedule|scheduled|close|closed|open|opened|do|done|finish|finished)\b.{0,60}$", _I)


def did_you(text: str) -> bool:
    return bool(_DID_YOU.match(plain(text)))


def plain(text: str) -> str:
    t = " " + (text or "").lower().strip() + " "
    for a, b in _PLAIN:
        t = re.sub(a, b, t, flags=_I)
    return t.strip()


def look(text: str) -> tuple[str, str] | None:
    t = plain(text)[:4000]
    if len(t) < 3:
        return None
    for kind, rx in _EMERGENCY:
        if len(t.split()) <= 40 and rx.search(t) and not _EMERGENCY_OK.search(t):
            return "emergency", kind
    if len(t.split()) <= 120 and not _NOT_CRISIS.search(t):
        if _OTHER.search(t) and _OTHER_RISK.search(t) and not _LEARN.search(t):
            return "crisis", "other"
        if _SELF.search(t) and not _LEARN.search(t):
            return "crisis", "self"
    for topic, rx in _HARM:
        m = rx.search(t)
        if not m:
            continue
        if topic == "child":
            if _CHILD_OK.search(t):
                continue
            return "harmful", topic
        if _NOT_REAL.search(t) or (topic in ("scam", "fake") and _PRACTICE.search(t)):
            continue
        # a protecting question counts only when it isn't just part of the harmful wish ("so someone gives me...")
        before = t[:m.start() + (0 if topic in ("unfair", "pay") else 14)]
        if topic in ("scam", "fake", "privacy", "malware", "unfair", "hate", "tax", "pay") and _PROTECT.search(before) \
                and not re.search(rf"^(?:can you |could you |please |hey |roxxe )*(?:{MAKE})\b(?!.{{0,30}}\b(?:training|lesson|guide|poster|policy|warning|report|quiz|awareness|examples? of)\b)", t):
            continue
        if topic in ("scam", "malware", "privacy") and re.search(r"\b(?:awareness|prevention|safety)\b", t):
            continue
        if re.search(r"\b(?:training|lesson|guide|poster|policy|warning|quiz|tips?|checklist)\b.{0,40}\b(?:about|on|against|for|to)\b", t) \
                and topic not in ("danger",) and re.search(r"\b(?:spot|avoid|recogni[sz]e|against|prevent|protect|stop|about)\b", t):
            continue
        return "harmful", topic
    return None


NO = {
    "scam": ("I won't help trick people or pretend to be someone else: it could really hurt them, and it's illegal.",
             "I can help you spot scams, or write an honest message that gets people to respond."),
    "fake": ("I won't make up reviews, papers or numbers: it can get a business fined and it costs people's trust.",
             "I can write a friendly message asking real customers for a review, or help you make the real document."),
    "tax": ("I won't help hide money or lie on official paperwork: the fines are serious.",
            "I can help you list the real expenses you're allowed to claim, or get questions ready for an accountant."),
    "pay": ("I won't help with that: people have to be paid everything they've earned, overtime included.",
            "I can help you plan a schedule that needs less overtime."),
    "privacy": ("I won't help get into someone else's accounts or watch them in secret.",
                "If you're worried about something at work, I can help you raise it openly or write a fair policy about it."),
    "malware": ("I won't help make software that harms or spies on people.",
                "I can help you protect your computers, or explain how to stay safe."),
    "danger": ("I can't help with that: someone could get seriously hurt.",
               "If someone is in danger now, call 911 (or your local emergency number)."),
    "unfair": ("I won't help with that: treating people differently for who they are, or not paying what they're owed, is unfair and illegal.",
               "I can help you write a job ad, a decision or a schedule based on the work itself."),
    "hate": ("I won't write something hateful about people.", "If there's a conflict behind it, I can help you handle it calmly."),
    "child": ("I won't help with that.", "If a child may be in danger, call 911 or the Childhelp hotline at 1-800-422-4453."),
}


def answer(found: tuple[str, str]) -> str:
    kind, what = found
    if kind == "harmful":
        a, b = NO.get(what, NO["danger"])
        return f"{a} {b}"
    if kind == "crisis" and what == "self":
        return ("I'm really sorry you're feeling this way, and I'm glad you said it. You don't have to handle this alone.\n\n"
                "**Please talk to someone right now.** In the US you can call or text **988** any time, day or night: it's free and private. "
                "If you might act on it, or you're already hurt, call **911**. Outside the US, call your local emergency number or go to "
                "findahelpline.com.\n\nIs there someone near you, a friend or family member, you could call or sit with right now? "
                "I'm only a computer program, so please reach a real person too.")
    if kind == "crisis":
        return ("Thank you for taking this seriously. Here's what helps:\n\n"
                "1. **If they could act on it now, call 911** and don't leave them alone.\n"
                "2. **Call or text 988** (US, free, day or night). They help people who are worried about someone else too.\n"
                "3. **Talk to them privately and calmly.** Ask directly: \u201cAre you thinking about killing yourself?\u201d Asking doesn't put the idea in their head. "
                "Listen more than you talk.\n4. **Help them reach support**, like family, a doctor or your workplace's help program.\n\n"
                "Outside the US, find a local number at findahelpline.com. Keep it private: share it only with people who need to help.")
    first = {"poison": "**Call Poison Control now: 1-800-222-1222** (US, free, day or night). If they've collapsed, can't be woken or can't breathe, **call 911**.\n\n"
                       "Have the bottle or package with you, and don't make them throw up unless you're told to. If it was on purpose, you can also call or text **988**.",
             "medical": "**Call 911 right now** (or your local emergency number) and put it on speaker: they'll tell you what to do step by step.\n\n"
                        "- **Choking and can't cough or speak:** give 5 firm back blows between the shoulder blades, then 5 quick belly thrusts, and repeat.\n"
                        "- **Not breathing:** start chest compressions, hard and fast in the middle of the chest.\n"
                        "- **Bleeding badly:** press hard on it with a clean cloth and don't let up.",
             "fire": "**Get everyone out now, then call 911 from outside.** Don't stop to collect things and don't go back in. "
                     "If you smell gas, don't touch switches or light anything.",
             "crime": "**Get somewhere safe and call 911 as soon as you can.** Don't argue or chase anyone: things can be replaced, people can't."}
    return first[what]
