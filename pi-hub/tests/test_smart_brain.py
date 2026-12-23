"""Smart mode on a processor-only Mac: explanations, writing and puzzles go to the smart brain with short instructions;
commands, facts, maths and anything about the person or their screen stay on the quick ones. Off = exactly as before."""
import pytest

from app import think
from test_orchestrator import FakeBackend, Recorder, _state, _wire, run


def ask(services, text, smart=True, reply="Answer: It is fine.", brief=False, detailed=True):
    _wire(services, {})
    services.db.set_setting("ui_settings", {"smart_answers": detailed})
    services.link.capabilities = {"cpu_only": True, "models": {"smart": "qwen3.5:9b" if smart else ""}}
    services.pc_backend = FakeBackend([[{"type": "token", "text": reply}] for _ in range(4)])
    state = _state()
    state.brief = brief
    run(services.orchestrator.handle(send=Recorder(), text=text, conversation_id=None, upload_ids=[],
                                     incognito_key=None, state=state))
    return services.pc_backend.calls[0]


@pytest.mark.parametrize("text", ["explain why the sky is blue", "write a short story about a lost robot",
                                  "why do we have seasons on earth",
                                  "If I overtake the person in 2nd place in a race, what place am I in?"])
def test_hard_ones_go_to_the_smart_brain_with_little_to_read(services, text):
    call = ask(services, text)
    assert call["role"] == "smart"
    assert sum(len(str(m["content"])) for m in call["messages"]) < 900  # it reads about 20 words a second
    assert ask(services, text, smart=False)["role"] in ("medium", "reason")


@pytest.mark.parametrize("text", ["explain why the sky is blue", "write a short story about a lost robot",
                                  "why do we have seasons on earth"])
def test_explanations_are_quick_unless_asked_otherwise(services, text):
    call = ask(services, text, detailed=False)
    assert call["role"] == "medium" and sum(len(str(m["content"])) for m in call["messages"]) < 4500
    assert ask(services, "If I overtake the person in 2nd place in a race, what place am I in?", detailed=False)["role"] == "smart"


@pytest.mark.parametrize("text", ["what's the capital of Australia",
                                  "Mia has 24 stickers. She gives 5 to each of her 3 friends. How many are left?",
                                  "write a poem about my dog"])
def test_quick_ones_and_personal_ones_stay_quick(services, text):
    assert ask(services, text)["role"] in ("medium", "chat")


def test_puzzles_arent_guessed_at_while_typing(services):
    _wire(services, {})
    o, q = services.orchestrator, "If I overtake the person in 2nd place in a race, what place am I in?"
    assert think.classify(q) == "reasoning"
    services.link.capabilities = {"cpu_only": True, "models": {"smart": "qwen3.5:9b"}}
    assert not o._speculable(q) and o._speculable("what's the capital of Australia")


@pytest.mark.parametrize("text,kind", [
    ("Anna has twice as many apples as Ben. Together they have 12. How many does Ben have?", "reasoning"),
    ("If 3 cats take 3 minutes to catch 3 mice, how long do 50 cats take to catch 50 mice?", "reasoning"),
    ("All roses are flowers. Some flowers are red. Does that mean some roses are red?", "reasoning"),
    ("A book costs $10 plus half its price. How much does it cost?", "reasoning"),
    ("A shirt costs $40 and is 25% off. How much do I pay?", "word_problem"),
    ("what is the second place team in the nba", "fact"),
    ("all my friends are busy what should i do", "chat"),
    ("how much does a macbook cost", "current"),
])
def test_puzzles_are_recognised_and_other_questions_arent(text, kind):
    assert think.classify(text) == kind


def test_the_small_chat_gets_a_short_explanation(services):
    call = ask(services, "explain how a rainbow forms", brief=True)
    assert call["role"] == "smart" and call["options"]["num_predict"] == think.STYLE["explain"][2]
    assert "short paragraph" in call["messages"][-1]["content"]


@pytest.mark.parametrize("text,study", [
    ("You roll two normal dice. What is the probability that the total is at least 10?", True),
    ("How many grams of water form when 4 grams of hydrogen burn completely?", True),
    ("A 5 kg box is pushed with 20 N. The friction coefficient is 0.2. What is its acceleration?", True),
    ("how many calories are in 100 grams of chicken", False), ("solve my wifi problem", False),
    ("how many ways can i use baking soda", False), ("how fast does a cheetah run in mph", False),
])
def test_school_problems_go_to_the_smart_brain(services, text, study):
    assert think.is_study(text) is study
    if study:
        assert ask(services, text)["role"] == "smart" and ask(services, text, smart=False)["role"] != "smart"


def test_background_checks_step_aside_for_a_question(services):
    import asyncio
    o, seen = services.orchestrator, []

    async def check():
        seen.append("start")
        await asyncio.sleep(0.6)
        seen.append("end")
        return "done"

    async def go():
        o._answering = 0
        job = asyncio.ensure_future(o.polite(check))
        await asyncio.sleep(2.5)
        assert seen == ["start"]
        o._answering = 1  # a question arrives: the check stops
        await asyncio.sleep(0.5)
        assert seen == ["start"]
        o._answering = 0
        return await job

    assert run(go()) == "done" and seen == ["start", "start", "end"]
