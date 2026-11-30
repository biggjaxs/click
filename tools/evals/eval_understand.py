"""Understanding test: messy everyday requests through Roxxe's real pipeline (rules first, then the AI planner for
what the rules don't cover; questions must NOT become actions). Needs Ollama with the given model.

    python tools/evals/eval_understand.py qwen2.5:1.5b
"""
import asyncio
import json
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "pi-hub"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "shared"))
sys.path.insert(0, HERE)
import llmchat  # noqa: E402
from app import language  # noqa: E402

llmchat.MODEL = sys.argv[1] if len(sys.argv) > 1 else "qwen2.5:1.5b"
APPS = ["Safari", "Notes", "Music", "Mail", "Messages", "Calendar", "Reminders", "Spotify", "Google Chrome", "Discord",
        "Microsoft Word", "Photos", "Finder", "System Settings", "Blender", "Zoom", "Slack", "Preview", "TextEdit"]
# request -> expected first skill (None = a question/chat: nothing should be done) and an optional field check
CASES = [
    ("ugh my screen is way too bright at night can u fix that", "night_shift", None),
    ("i need to remember to call mom tmrw at 5", "reminder", None),
    ("throw on some kendrick", "play_music", lambda s: "kendrick" in json.dumps(s).lower()),
    ("can you get discord up for me", "open_app", lambda s: s[0]["app"] == "Discord"),
    ("jot down that the wifi password is on the fridge", "new_note", None),
    ("kill spotify its being weird", "quit_app", None),
    ("its too loud", "volume", lambda s: s[0].get("action") == "down"),
    ("i wanna write a paragraph in word about climate change", "open_app", lambda s: s[0]["app"] == "Microsoft Word"),
    ("shoot sarah a text saying im running late", "send_message", lambda s: s[-1]["to"].lower() == "sarah"),
    ("i cant focus, block distractions for like half an hour", "focus", lambda s: s[0].get("minutes") == 30),
    ("take a pic of my screen", "screenshot", None),
    ("can you make it so my mac doesnt use dark mode anymore", "dark_mode", lambda s: s[0].get("on") is False),
    ("pull up my calendar and also put on some lofi", "open_app", lambda s: any(x["skill"] == "play_music" for x in s)),
    ("dim the screen a bit", "brightness", None),
    ("let mom know ill be home at 6", "send_message", None),
    ("bring up chrome", "open_app", lambda s: s[0]["app"] == "Google Chrome"),
    ("close everything except safari", None, None),
    ("set a timer for 10 min to focus", "focus", None),
    ("make it louder", "volume", lambda s: s[0].get("action") == "up"),
    ("skip this song", "music_control", lambda s: s[0].get("action") == "next"),
    ("pause the music", "music_control", lambda s: s[0].get("action") == "pause"),
    ("open my downloads", "open_file", None),
    ("new note: buy milk", "new_note", None),
    ("write an email to my boss saying ill be late", "email_draft", None),
    ("remind me in 20 minutes to check the oven", "reminder", None),
    ("lock my mac", "lock_screen", None),
    ("turn off the wifi", "wifi", lambda s: s[0].get("on") is False),
    ("play the album 1989", "play_music", None),
    ("every morning at 8 open mail", "routine", None),
    ("undo that", "undo", None),
    ("whats 15 percent of 80", None, None),
    ("tell me a joke", None, None),
    ("why is the sky blue", None, None),
    ("i'm bored", None, None),
    ("look up how tall the eiffel tower is", None, None),
    ("whats the weather like", None, None),
    ("how do i make a folder", None, None),
    ("who are you", None, None),
    ("what does this button do", None, None),
    ("can you explain what ram is", None, None),
]


HELD_OUT = [
    ("yo put on some taylor swift", "play_music", None),
    ("my eyes hurt the screen is so bright", "brightness", None),
    ("could you open up zoom for me real quick", "open_app", lambda s: s[0]["app"] == "Zoom"),
    ("get rid of slack", "quit_app", None),
    ("make a note that the car is due for service in may", "new_note", None),
    ("hit up jake and tell him the game starts at 7", "send_message", None),
    ("ping mom saying call me back", "send_message", None),
    ("can u make the sound lower", "volume", lambda s: s[0].get("action") == "down"),
    ("go to youtube", "open_url", None),
    ("next song please", "music_control", None),
    ("lemme focus for an hour", "focus", lambda s: s[0].get("minutes") == 60),
    ("remind me tomorrow morning to take out the trash", "reminder", None),
    ("switch to dark mode", "dark_mode", None),
    ("screenshot this", "screenshot", None),
    ("open the calculator", "open_app", None),
    ("start a 15 minute timer", "reminder", None),
    ("email sarah about lunch friday", "email_draft", None),
    ("every weekday at 9 open slack", "routine", None),
    ("turn the wifi back on", "wifi", lambda s: s[0].get("on") is True),
    ("mute everything", "volume", None),
    ("whats the time in tokyo", None, None),
    ("how far away is the sun", None, None),
    ("you're awesome", None, None),
    ("what can you do", None, None),
    ("is it going to rain today", None, None),
    ("how do i change my wallpaper", None, None),
    ("whats a good name for a dog", None, None),
    ("summarize this article", None, None),
    ("where is the wifi icon", None, None),
    ("can you help me with my homework", None, None),
]
FRESH = [  # never used for tuning: the honest number
    ("crank up the volume", "volume", lambda s: s[0].get("action") == "up"),
    ("fire up spotify and play some jazz", "play_music", None),
    ("text my sister that dinner is ready", "send_message", None),
    ("can you open finder", "open_app", None),
    ("make my screen dimmer", "brightness", None),
    ("tell alex i said hi", "send_message", None),
    ("quiet down the music", "volume", None),
    ("open notes and write a grocery list with eggs and milk", "new_note", None),
    ("i need to study for 45 minutes", "focus", lambda s: s[0].get("minutes") == 45),
    ("set a reminder for 3pm to call the dentist", "reminder", None),
    ("shut off bluetooth", "open_settings", None),
    ("go back a song", "music_control", None),
    ("open google docs", "open_url", None),
    ("put my mac to sleep", "sleep", None),
    ("whats 20 times 34", None, None),
    ("explain how wifi works", None, None),
    ("do you like music", None, None),
    ("what should i eat for dinner", None, None),
    ("who won the game last night", None, None),
    ("how do i take a screenshot", None, None),
]
if os.environ.get("HELD_OUT"):
    CASES = HELD_OUT
if os.environ.get("FRESH"):
    CASES = FRESH


async def planner(text):
    sysmsg = (language.PLANNER_PROMPT.replace("{last_app}", "none").replace("{live}", "nothing running")
              + "\nApps on this Mac: " + ", ".join(APPS))
    out = []
    async for ev in llmchat.chat([{"role": "system", "content": sysmsg}, {"role": "user", "content": language.rewrite(text)}],
                                 None, fmt=language.PLAN_SCHEMA, options={"num_predict": 200, "temperature": 0}):
        out.append(ev["text"])
    try:
        return language.validate_llm_plan(json.loads("".join(out)), text)
    except Exception:  # noqa: BLE001
        return None


async def main():
    ok, rule_hits, ts = 0, 0, []
    for text, want, check in CASES:
        t = time.time()
        st = language.DialogState()
        p = language.plan(text, st)
        steps, how = (p["plan"], "rules") if p else (None, "")
        if steps is None and language.looks_like_command(text) and not getattr(st, "no_plan", False):
            steps, how = await planner(text), "AI"
        rule_hits += how == "rules"
        dt = time.time() - t
        ts.append(dt)
        got = steps[0]["skill"] if steps else None
        good = (want is None and not steps) or (bool(steps) and want in [x["skill"] for x in steps] and (check is None or check(steps)))
        ok += good
        print(f"{'OK ' if good else 'BAD'} {dt:4.1f}s {how or '-':5} {text[:50]:50} -> {json.dumps(steps)[:110] if steps else None}")
    print(f"\n{ok}/{len(CASES)} understood [{llmchat.MODEL}], {rule_hits} by the instant rules, "
          f"slowest {max(ts):.1f}s")


asyncio.run(main())
