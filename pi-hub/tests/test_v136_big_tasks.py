"""Bigger jobs: read into steps from the words, however they're worded; everyday commands untouched."""
from app import agent

BIG = {
    "find 20 youtubers under 50k subscribers who make fitness videos and draft an email to each":
        ["find_youtubers", "draft_emails"],
    "find me 15 small gaming youtubers and put them in a spreadsheet": ["find_youtubers", "spreadsheet"],
    "get 10 cooking channels on youtube with less than 100k subs and email them about a collab":
        ["find_youtubers", "draft_emails"],
    "I need 20 tech reviewers on youtube under 30k subs, make a spreadsheet": ["find_youtubers", "spreadsheet"],
    "find 10 coffee shops in duluth and put them in a spreadsheet": ["find_items", "spreadsheet"],
    "find 8 dentists in minneapolis and save the list in a note": ["find_items", "note"],
    "find 10 plumbers in st paul and draft emails asking for a quote": ["find_items", "draft_emails"],
    "plan a 3 day trip to chicago and save it as a note": ["search_web", "write", "note"],
    "make me a weekly meal plan and put it in my notes": ["write", "note"],
    "put together a packing list for a beach vacation and save it in notes": ["write", "note"],
    "make a list of 10 coffee shops in duluth in a note": ["find_items", "note"],
}
SMALL = ["play some drake", "what is the capital of france", "remind me to call mom at 5", "open safari and go to youtube",
         "show me how to make a spreadsheet in numbers", "how do I email someone", "make flashcards from this page",
         "write an email to my teacher", "search youtube for cat videos", "set a timer for 10 minutes", "find my resume",
         "write me a poem about the ocean", "explain photosynthesis", "find duplicate files", "help me with my homework"]


def test_big_jobs_become_steps():
    for text, tools in BIG.items():
        assert [s["tool"] for s in agent.rule_plan(text)] == tools, text
        assert agent.is_big_task(text), text


def test_everyday_commands_are_not_big_jobs():
    for text in SMALL:
        assert not agent.is_big_task(text), text


def test_numbers_topics_and_limits():
    p = agent.rule_plan("find me 10 gaming creators between 10k and 100k subs and email them about a sponsorship")
    assert p[0]["args"] == {"topic": "gaming", "count": 10, "max_subscribers": 100000, "min_subscribers": 10000}
    assert p[1]["args"]["instructions"] == "about a sponsorship"
    assert agent.topic_of("look for youtube channels about personal finance with less than 20k subscribers") == \
        "personal finance"
    assert agent.subs_number("29.1K subscribers") == 29100
    assert agent.number("50k") == 50000


def test_ai_plan_is_checked():
    raw = ('{"steps":[{"tool":"find_items","args":{"what":"x","count":3},"save_as":"a","say":"Find"},'
           '{"tool":"hack_computer","args":{},"say":"no"},{"tool":"spreadsheet","args":{"items":"$zzz"},"say":"Sheet"}]}')
    steps = agent.parse_plan(raw)
    assert [s["tool"] for s in steps] == ["find_items", "spreadsheet"]
    assert steps[1]["args"]["items"] == "$a"  # pointed at the list that exists


def test_items_cleaned_and_emails_filled():
    items = agent.clean_items([{"name": "Best Plumbers Serving Saint Paul", "detail": ""},
                               {"name": "Norblom Plumbing", "detail": "Not provided in the given text"},
                               {"name": "Norblom Plumbing", "detail": "x"}], 5)
    assert [i["name"] for i in items] == ["Norblom Plumbing"] and items[0]["detail"] == ""
    subj, body = agent.fill_email({"subject": "Collab with [NAME]", "body": "Hi [NAME], love your [TOPIC] videos."},
                                  {"name": "HIGH Fitness"}, "fitness")
    assert subj == "Collab with HIGH Fitness" and "love your fitness videos" in body


def test_channels_parsed_from_youtube_page():
    import json
    data = {"contents": [{"channelRenderer": {"title": {"simpleText": "Naomi Joy Fitness"},
                                              "videoCountText": {"simpleText": "18.6K subscribers"},
                                              "subscriberCountText": {"simpleText": "@NaomiJoyFitness"},
                                              "navigationEndpoint": {"browseEndpoint": {"canonicalBaseUrl": "/@NaomiJoyFitness"}},
                                              "descriptionSnippet": {"runs": [{"text": "Business: naomi@example.com"}]}}}]}
    html = f"<script>var ytInitialData = {json.dumps(data)};</script>"
    c = agent.parse_channels(html)[0]
    assert c["subs"] == 18600 and c["url"] == "https://www.youtube.com/@NaomiJoyFitness" and c["email"] == "naomi@example.com"
