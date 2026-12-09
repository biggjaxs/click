"""Roxxe's language understanding: polite phrasing, several steps at once, 'it' / 'that' / 'again'."""
from app.language import DialogState, looks_like_command, plan, remember, validate_llm_plan


def steps(text, st=None):
    p = plan(text, st)
    return p["plan"] if p else None


def test_no_trigger_word_or_politeness_needed():
    for t in ("open safari", "can you open safari for me", "could you please open safari", "have clicky open safari",
              "hey, open safari please", "I want you to open safari"):
        assert steps(t) == [{"skill": "open_app", "app": "Safari"}], t


def test_many_steps_in_one_message():
    assert steps("open notes, create a new note and put in a paragraph on why global warming is bad") == [
        {"skill": "open_app", "app": "Notes"},
        {"skill": "new_note", "compose": "a paragraph on why global warming is bad"}]
    assert steps("open calculator and then open safari") == [
        {"skill": "open_app", "app": "Calculator"}, {"skill": "open_app", "app": "Safari"}]
    assert steps("open safari and search for pizza near me")[1]["url"].endswith("q=pizza+near+me")
    # the words inside what you write aren't split into steps
    assert steps("open notes and type eggs and milk")[-1] == {"skill": "new_note", "text": "eggs and milk"}


def test_it_that_and_again():
    st = DialogState()
    p = plan("open spotify", st)
    remember(st, p["plan"], p["summary"])
    assert steps("close it", st) == [{"skill": "quit_app", "app": "Spotify"}]
    p = plan("play Levitating", st)
    remember(st, p["plan"], p["summary"])
    assert {k: steps("play it again", st)[-1][k] for k in ("skill", "query")} == {"skill": "play_music", "query": "Levitating"}
    assert steps("do it again", st) == p["plan"]
    remember(st, [{"skill": "open_app", "app": "Notes"}], "Open Notes")
    assert steps("type hello in it", st)[-1] == {"skill": "new_note", "text": "hello"}


def test_questions_stay_questions():
    for t in ("what is the weather", "write a poem about cats", "where is wifi", "why is the sky blue?"):
        assert steps(t) is None, t
    assert not looks_like_command("show me where the wifi is")
    assert looks_like_command("fire up safari and look for flights")


def test_ai_plans_are_checked():
    assert validate_llm_plan({"steps": [{"skill": "none"}]}) is None
    assert validate_llm_plan({"steps": [{"skill": "rm -rf", "app": "x"}, {"skill": "open_app", "app": "Safari"}]}) == [
        {"skill": "open_app", "app": "Safari"}]
    assert validate_llm_plan({"steps": [{"skill": "open_url", "url": "file:///etc/passwd"}]}) is None


def test_titles_and_values_never_include_command_words():
    assert steps("open notes and make me a note titled keyboard")[-1] == {"skill": "new_note", "title": "keyboard", "text": ""}
    assert steps("make a note called groceries with apples, bread and milk") == [
        {"skill": "new_note", "title": "groceries", "text": "apples, bread and milk"}]
    assert steps("create a new note titled 'Ideas' that says build a robot") == [
        {"skill": "new_note", "title": "Ideas", "text": "build a robot"}]
    assert steps("make a note titled keyboard and write a paragraph about mechanical keyboards in it") == [
        {"skill": "new_note", "title": "keyboard", "compose": "a paragraph about mechanical keyboards"}]
    assert steps("make a quick note: dentist tuesday") == [{"skill": "new_note", "text": "dentist tuesday"}]


def test_indirect_requests_and_typos():
    assert steps("I want to listen to Levitating")[-1]["query"] == "Levitating"
    drake = steps("put on some Drake")[-1]
    assert drake["query"] == "Drake" and drake["hint"] == "artist" and drake["shuffle"]
    song = steps("play blinding lights by the weeknd")[-1]
    assert song["song"] == "blinding lights" and song["artist"] == "the weeknd" and song["kind"] == "song"
    assert steps("play my workout playlist")[-1]["playlist"] == "workout"
    assert steps("play songs by taylor swift")[-1]["artist"] == "taylor swift"
    assert steps("I need to write down eggs and milk") == [{"skill": "new_note", "text": "eggs and milk"}]
    assert steps("let me check my email") == [{"skill": "open_app", "app": "Mail"}]
    assert steps("opne safari") == [{"skill": "open_app", "app": "Safari"}]
    assert steps("open notse and wirte hello there")[-1] == {"skill": "new_note", "text": "hello there"}
    # your own words are never "corrected"
    assert steps("make a note saying opne the windos")[-1]["text"] == "opne the windos"


def test_new_abilities():
    import datetime as dt

    now = dt.datetime(2026, 11, 25, 14, 0)
    assert steps("text mom saying I'm on my way") == [{"skill": "send_message", "to": "mom", "text": "I'm on my way"}]
    assert steps("add eggs to my groceries note") == [{"skill": "append_note", "title": "groceries", "text": "eggs"}]
    assert steps("write an email to sara@x.com saying thanks for lunch")[0]["skill"] == "email_draft"
    r = plan("remind me to call mom at 5pm", now=now)["plan"][0]
    assert r["text"] == "call mom" and r["when"] == "2026-11-25T17:00"
    assert steps("turn the volume down")[0] == {"skill": "volume", "action": "down"}
    assert steps("turn on dark mode") == [{"skill": "dark_mode", "on": True}]
    assert steps("open my resume") == [{"skill": "open_file", "query": "resume"}]
    assert steps("take a screenshot") == [{"skill": "screenshot"}]


def test_lessons():
    from app.guides import find

    title, st = find("show me how to send an email")
    assert st[0]["app"] == "Mail" and any(s.get("target") == "Send" for s in st)
    assert find("how do I make pancakes") is None  # a cooking question, not a computer lesson
    assert find("walk me through connecting to wifi")[1]  # built-in
    assert find("show me how to add a contact") == ("How to add a contact", [])  # the AI writes this one


def test_brightness_and_night_shift():
    assert steps("dim the screen") == [{"skill": "brightness", "action": "down"}]
    assert steps("its too bright") == [{"skill": "brightness", "action": "down"}]
    assert steps("make the screen brighter") == [{"skill": "brightness", "action": "up"}]
    assert steps("set brightness to 40%") == [{"skill": "brightness", "action": "set", "level": 40}]
    assert steps("my screen is way too bright at night") == [{"skill": "night_shift", "on": True}]
    assert steps("turn off night shift") == [{"skill": "night_shift", "on": False}]


def test_the_ways_people_ask_to_send_a_text():
    def msg(t):
        s = steps(t)
        return s and s[-1].get("skill") == "send_message" and (s[-1]["to"], s[-1]["text"])
    assert msg("shoot sarah a text saying im running late") == ("sarah", "im running late")
    assert msg("tell john im on my way") == ("john", "Im on my way")
    assert msg("let sarah know im running late") == ("sarah", "Im running late")
    assert msg("tell mom that I love her") == ("mom", "I love you")      # said TO her
    assert msg("tell dad he is the best") == ("dad", "You are the best")
    assert msg("ask mike if he wants pizza") == ("mike", "Do you want pizza?")
    assert msg("ask mom if shes coming to dinner") == ("mom", "Are you coming to dinner?")
    assert msg("reply to sarah saying ok") == ("sarah", "ok")
    assert msg("send a message to mom that i love her") == ("mom", "I love you")
    for t in ("tell me a joke", "tell me about space", "let me know when its done"):
        assert not msg(t), t


def test_spotify():
    s = steps("play drake on spotify")
    assert s[0] == {"skill": "open_app", "app": "Spotify"} and s[1]["player"] == "spotify" and s[1]["query"] == "drake"
    s = steps("play blinding lights by the weeknd on apple music")
    assert s[0]["app"] == "Music" and s[1]["player"] == "music" and s[1]["song"] == "blinding lights"


def test_everyday_phrasings_from_the_understanding_bench():
    first = lambda t: (steps(t) or [{}])[0]  # noqa: E731
    assert steps("throw on some kendrick")[-1]["skill"] == "play_music"
    assert first("its too loud") == {"skill": "volume", "action": "down"}
    assert first("crank up the volume") == {"skill": "volume", "action": "up"}
    assert first("quiet down the music") == {"skill": "volume", "action": "down"}  # quiet, not "quit"
    assert first("can u make the sound lower") == {"skill": "volume", "action": "down"}
    assert first("ugh my screen is way too bright at night can u fix that") == {"skill": "night_shift", "on": True}
    assert first("my eyes hurt the screen is so bright") == {"skill": "brightness", "action": "down"}
    assert first("i cant focus, block distractions for like half an hour") == {"skill": "focus", "minutes": 30}
    assert first("lemme focus for an hour") == {"skill": "focus", "minutes": 60}
    assert first("start a 15 minute timer")["skill"] == "reminder"
    assert first("open google docs") == {"skill": "open_url", "url": "https://docs.google.com"}
    assert first("put my mac to sleep") == {"skill": "sleep"}
    assert first("shut off bluetooth")["skill"] == "open_settings"
    assert first("hit up jake and tell him the game starts at 7")["skill"] == "send_message"
    r = steps("i need to remember to call mom tmrw at 5")[0]
    assert r["skill"] == "reminder" and r["when_text"] == "tomorrow at 5"
    s = steps("i wanna write a paragraph in word about climate change")
    assert s[0] == {"skill": "open_app", "app": "Microsoft Word"} and s[1]["compose"].startswith("a paragraph about")
    assert [x["skill"] for x in steps("pull up my calendar and also put on some lofi")] == ["open_app", "open_app", "play_music"]
    assert steps("close everything except safari") is None and steps("look up how tall the eiffel tower is") is None
    assert not looks_like_command("can you help me with my homework")


def test_questions_never_become_invented_actions():
    from app import guides
    from app import language as L

    V = L.validate_llm_plan
    assert V({"steps": [{"skill": "open_app", "app": "iBooks"}, {"skill": "play_music", "query": "good books"}]},
             "can you recommend a good book") is None
    assert V({"steps": [{"skill": "empty_trash"}, {"skill": "screenshot"}]}, "Give me a 3-step plan to clean my desk") is None
    assert V({"steps": [{"skill": "open_app", "app": "Discord"}]}, "can you get discord up for me")
    assert V({"steps": [{"skill": "night_shift", "on": True}]}, "ugh my screen is way too bright at night")
    store = "Read this: 'The store opens at 9 on weekdays and 11 on weekends.' What time does it open on Saturday?"
    assert L.plan(store, L.DialogState()) is None
    assert L.plan("open slack every day at 9", L.DialogState())["plan"][0]["skill"] == "routine"
    assert not guides.find("i want to learn guitar") and not guides.find("teach me spanish")
    assert guides.find("teach me how to use krita") and guides.find("i want to learn excel")


def test_corrections_and_getting_things_back():
    from app import language as L

    def after(first, second):
        st = L.DialogState()
        p = L.plan(first, st)
        L.remember(st, p["plan"], p["summary"])
        q = L.plan(second, st)
        return q and q["plan"]

    assert after("open chrome", "no i meant safari") == [{"skill": "undo"}, {"skill": "open_app", "app": "Safari"}]
    assert after("focus for 25 minutes", "actually make it 45 minutes")[-1]["minutes"] == 45
    assert after("text mom im running late", "no i meant dad") == [
        {"skill": "send_message", "to": "dad", "text": "im running late"}]  # a sent text can't be undone
    assert after("open chrome", "no thanks") is None and after("open chrome", "wait never mind") is None
    assert after("open chrome", "no the other one") is None  # unclear: the chat asks which one
    for t in ("how do i get that back", "oops undo that", "i didn't mean that", "bring it back"):
        assert L.plan(t, L.DialogState())["plan"] == [{"skill": "undo"}], t


def test_new_skills_tidy_quit_unused_move_window():
    from app import language as L

    P = lambda t: (L.plan(t, L.DialogState()) or {}).get("plan")  # noqa: E731
    assert P("tidy my downloads") == [{"skill": "organize_files", "folder": "downloads"}]
    assert P("move all the receipts in my desktop into a folder called taxes") == [
        {"skill": "organize_files", "folder": "desktop", "match": "receipts", "into": "Taxes"}]
    assert P("close the apps i haven't used in an hour") == [{"skill": "quit_apps"}]
    assert P("put it on the other monitor") == [{"skill": "move_window"}]
    assert P("move safari to the other screen") == [{"skill": "open_app", "app": "Safari"}, {"skill": "move_window"}]
    assert P("close safari") == [{"skill": "quit_app", "app": "Safari"}]


def test_bigger_requests_split_into_steps_and_listen_mode():
    from app import language as L
    from app import think

    assert think.split_steps("find my budget file, then summarize it, and after that make a note of the main numbers") \
        == ["find my budget file", "summarize it", "make a note of the main numbers"]
    assert think.split_steps("1. open notes 2. write buy milk 3. set a timer for 5 minutes") == [
        "open notes", "write buy milk", "set a timer for 5 minutes"]
    assert think.split_steps("what is the capital of france then germany") is None
    assert think.split_steps("research the best laptops under 1000 and put them in a spreadsheet") is None
    P = lambda t: (L.plan(t, L.DialogState()) or {}).get("plan")  # noqa: E731
    assert P("take notes on this lecture") == [{"skill": "listen", "op": "start", "topic": "lecture"}]
    assert P("stop taking notes") == [{"skill": "listen", "op": "stop"}]
    assert P("make a note buy milk")[0]["skill"] == "new_note"


def test_any_everyday_wording_of_a_device_command():
    """Speech and typing come in every word order: they all mean the same few commands. Questions, writing and
    comments are never turned into commands."""
    from app import language as L

    def sk(t):
        p = L.plan(t, L.DialogState())
        return [(s["skill"], s.get("action", s.get("on"))) for s in (p or {}).get("plan", [])]

    for t in ("can you lower my brightness", "turn down the brightness a bit", "make the display dimmer",
              "ugh the screen is way too bright", "darken the screen"):
        assert sk(t) == [("brightness", "down")], t
    for t in ("turn up the brightness", "i can barely see my screen", "brighten up my screen"):
        assert sk(t) == [("brightness", "up")], t
    assert sk("can you put my mac in dark mode") == [("dark_mode", True)]
    assert sk("get out of dark mode") == [("dark_mode", False)]
    assert sk("disconnect from wifi") == [("wifi", False)]
    assert sk("wifi back on please") == [("wifi", True)]
    assert sk("quiet it down") == [("volume", "down")]
    assert sk("snap my screen")[0][0] == "screenshot"
    assert L.canonical("timer ten minutes") == "set a timer for 10 minutes"
    for t in ("how do i turn up the brightness on my iphone", "write a story about a dark night",
              "the movie was too loud honestly", "open safari and turn the volume up", "is dark mode better for your eyes",
              "email my teacher that the wifi at school is down"):
        assert L.canonical(t) is None, t
