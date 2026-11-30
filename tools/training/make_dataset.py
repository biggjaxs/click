"""Training examples for Roxxe's request planner: thousands of everyday ways of asking Roxxe to do things, each
paired with the exact steps Roxxe should take (labelled by Roxxe's own rules, so every label is correct), plus
questions and chat that must NOT turn into actions.

    python tools/training/make_dataset.py            # -> tools/training/click_planner.jsonl (chat format)

Each line: {"messages": [{"role": "system", ...}, {"role": "user", "content": request},
                         {"role": "assistant", "content": '{"steps":[...]}'}]}
"""
from __future__ import annotations

import json
import os
import random
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "pi-hub"))
sys.path.insert(0, os.path.join(HERE, "..", "..", "shared"))
from app import language  # noqa: E402

random.seed(7)
APPS = ["Safari", "Notes", "Music", "Mail", "Messages", "Calendar", "Spotify", "Discord", "Zoom", "Slack", "Photos",
        "Finder", "Preview", "TextEdit", "Microsoft Word", "Google Chrome", "Calculator", "FaceTime", "Maps", "Pages"]
CASUAL_APP = {"Google Chrome": ["chrome", "google chrome"], "Microsoft Word": ["word", "microsoft word"]}
PEOPLE = ["mom", "dad", "sarah", "jake", "alex", "my sister", "my brother", "emma", "chris", "grandma", "maya", "sam"]
SONGS = ["levitating", "blinding lights", "bohemian rhapsody", "shape of you", "hotel california", "bad guy"]
ARTISTS = ["drake", "taylor swift", "the weeknd", "kendrick", "billie eilish", "the beatles", "bad bunny", "sza"]
MESSAGES = ["im running late", "call me when you can", "dinner is ready", "ill be home at 6", "happy birthday",
            "can you pick me up", "on my way", "love you", "see you soon", "the game starts at 7"]
TASKS = ["call mom", "take out the trash", "pay the electric bill", "study for the test", "water the plants",
         "check the oven", "stretch", "email the teacher", "feed the dog", "buy milk"]
WHEN = ["at 5", "at 7pm", "tomorrow at 9", "in 20 minutes", "tomorrow morning", "tonight at 8", "in an hour"]
LEAD = ["", "", "", "can you ", "could you ", "please ", "hey clicky ", "yo ", "ok ", "can u ", "pls "]
TAIL = ["", "", "", " please", " for me", " real quick", " thanks", " rn"]

TEMPLATES = [
    lambda: f"{random.choice(['open', 'launch', 'pull up', 'fire up', 'bring up', 'start'])} {_app()}",
    lambda: f"{random.choice(['close', 'quit', 'kill', 'shut', 'get rid of'])} {_app()}",
    lambda: f"{random.choice(['play', 'put on', 'throw on', 'blast', 'queue up'])} {random.choice(SONGS + ARTISTS)}",
    lambda: f"play some {random.choice(ARTISTS)}",
    lambda: f"play {random.choice(SONGS)} by {random.choice(ARTISTS)}",
    lambda: f"play {random.choice(ARTISTS)} on spotify",
    lambda: random.choice(["pause the music", "pause", "skip this song", "next song", "go back a song", "resume the music"]),
    lambda: random.choice(["turn it up", "make it louder", "its too loud", "turn the volume down", "mute", "crank up the volume",
                           "quiet down the music", "set the volume to 40", "can u make the sound lower"]),
    lambda: random.choice(["dim the screen", "make the screen brighter", "its too bright", "max brightness",
                           "set brightness to 60%", "my screen is too bright at night", "turn on night shift",
                           "turn off night shift"]),
    lambda: random.choice(["turn on dark mode", "switch to light mode", "turn off the wifi", "turn the wifi back on",
                           "take a screenshot", "take a pic of my screen", "lock my mac", "put my mac to sleep",
                           "empty the trash"]),
    lambda: f"{random.choice(['text', 'message', 'send a text to', 'shoot', 'tell', 'let'])} {random.choice(PEOPLE)} "
            f"{random.choice(['saying ', 'that ', ''])}{random.choice(MESSAGES)}".replace("let ", "let ", 1),
    lambda: f"let {random.choice(PEOPLE)} know {random.choice(MESSAGES)}",
    lambda: f"ask {random.choice(PEOPLE)} if {random.choice(['he', 'she'])} {random.choice(['wants pizza', 'is coming to dinner', 'can call me'])}",
    lambda: f"remind me to {random.choice(TASKS)} {random.choice(WHEN)}",
    lambda: f"{random.choice(['i need to remember to', 'dont let me forget to'])} {random.choice(TASKS)} {random.choice(WHEN)}",
    lambda: f"{random.choice(['make a note', 'jot down', 'new note:', 'write a note'])} {random.choice(['that the wifi password is on the fridge', 'buy eggs and milk', 'the meeting moved to friday'])}",
    lambda: f"{random.choice(['focus for', 'help me focus for', 'i need to study for', 'block distractions for'])} "
            f"{random.choice(['25 minutes', 'an hour', 'half an hour', '45 min'])}",
    lambda: f"{random.choice(['set a timer for', 'start a timer for'])} {random.choice(['5 minutes', '10 min', '20 minutes'])}",
    lambda: f"every {random.choice(['morning', 'weekday', 'night', 'day'])} at {random.choice(['8', '9am', '10pm', '7:30'])} "
            f"{random.choice(['open mail', 'open slack', 'turn on night shift', 'play my focus playlist'])}",
    lambda: random.choice(["undo that", "put it back", "what are my routines", "stop my morning routine"]),
    lambda: f"open {random.choice(['google docs', 'youtube', 'gmail', 'netflix', 'google drive'])}",
    lambda: f"write {random.choice(['a paragraph', 'a poem', 'an essay'])} in {random.choice(['word', 'pages', 'textedit'])} "
            f"about {random.choice(['climate change', 'the ocean', 'my summer'])}",
]
QUESTIONS = ["whats the capital of france", "why is the sky blue", "tell me a joke", "how do i make a folder",
             "what does this button do", "explain what ram is", "who are you", "i'm bored", "whats 15 percent of 80",
             "how far is the moon", "what should i eat for dinner", "can you help me with my homework",
             "look up how tall the eiffel tower is", "is it going to rain today", "what can you do", "you're awesome",
             "whats a good name for a dog", "how does wifi work", "do you like music", "summarize this article"]


def _app():
    a = random.choice(APPS)
    return random.choice(CASUAL_APP.get(a, [a.lower(), a]))


def examples(n: int = 3000):
    system = (language.PLANNER_PROMPT.replace("{last_app}", "none").replace("{live}", "nothing running")
              + "\nApps on this Mac: " + ", ".join(APPS))
    seen, out = set(), []
    tries = 0
    while len(out) < n and tries < n * 20:
        tries += 1
        req = (random.choice(LEAD) + random.choice(TEMPLATES)() + random.choice(TAIL)).strip()
        if req in seen:
            continue
        p = language.plan(req, language.DialogState())
        if not p:
            continue  # only requests Roxxe's rules understand for sure: every label is right
        seen.add(req)
        answer = json.dumps({"steps": p["plan"]}, ensure_ascii=False)
        out.append({"messages": [{"role": "system", "content": system}, {"role": "user", "content": req},
                                 {"role": "assistant", "content": answer}]})
    for q in QUESTIONS * 6:  # questions and chat: nothing to do
        req = (random.choice(LEAD) + q).strip()
        out.append({"messages": [{"role": "system", "content": system}, {"role": "user", "content": req},
                                 {"role": "assistant", "content": '{"steps":[{"skill":"none"}]}'}]})
    random.shuffle(out)
    return out


if __name__ == "__main__":
    data = examples()
    path = os.path.join(HERE, "click_planner.jsonl")
    with open(path, "w") as f:
        for ex in data:
            f.write(json.dumps(ex, ensure_ascii=False) + "\n")
    print(f"wrote {len(data)} examples to {path}")
