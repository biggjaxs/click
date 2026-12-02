"""Features 40-60: the words that reach each one, and the pieces that don't need the Mac."""
from app import extras


def test_words_reach_each_feature():
    cases = {"what should I back up": "backup_plan", "am I offline": "offline", "translate my screen to spanish":
             "translate_screen", "what does this button do": "explain_button", "explain what I'm looking at":
             "explain_screen", "teach me excel": "course", "next lesson": "course_next",
             "is it safe to delete my downloads folder": "safe_check", "tell me about my mac": "mac_profile",
             "why is my mac so slow": "mac_slow", "what could you automate for me": "automate_ideas",
             "how can I work faster": "workflow_tips", "what do you recommend": "recommend",
             "start a project called bakery website, goal: launch the site": "project_new",
             "add to my bakery website project: finished the logo": "project_note",
             "what's next for bakery website": "project_next", "make a skill that helps me write lyrics": "skill_new",
             "what skills do you have": "skill_list", "show my learning timeline": "timeline",
             "organize your memory": "memory_tidy", "export my work setup shortcut": "workflow_export",
             "import a workflow": "workflow_import", "that's wrong": "correction"}
    for text, kind in cases.items():
        assert (extras.which(text) or [None])[0] == kind, text
    for text in ["teach me how to send an email", "play drake", "open safari", "remind me to call mom",
                 "what is the capital of france"]:
        assert extras.which(text) is None, text
    assert extras.which("start a project called bakery website, goal: launch the site")[1] == {
        "name": "bakery website", "goal": "launch the site"}


def test_risk_levels():
    assert extras.risk_of("delete", "my documents folder")[0] == "high"
    assert extras.risk_of("turn off", "filevault")[0] == "high"
    assert extras.risk_of("delete", "my downloads folder")[0] == "medium"
    assert extras.risk_of("delete", "old screenshots")[0] == "low"


def test_page_fragments_joined():
    text, more = extras.paragraphs("Duluth is a\ncity\nin the U.S. state of\nMinnesota\n.\nIt is big.")
    assert "Duluth is a city in the U.S. state of Minnesota." in text and not more
