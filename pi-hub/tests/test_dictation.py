"""Dictation: the instant clean-up, the AI's tidy-up and its safety check (it must not answer or add things)."""
import asyncio

from app import dictation


def test_the_instant_clean_up():
    r = dictation.rules
    assert r("um so i think we should uh meet at at 4 comma maybe in the back room period new paragraph also can you "
             "bring the the invoices question mark") == \
        "So I think we should meet at 4, maybe in the back room.\n\nAlso can you bring the invoices?"
    assert r("Um, hi Sam. So I think we should, uh, meet at four.") == "Hi Sam. So I think we should meet at four."
    assert r("the order for friday is ready. scratch that. the order for saturday is ready") == "The order for saturday is ready."
    assert r("Ahmed and Uma will hum along") == "Ahmed and Uma will hum along."  # real words are kept
    assert r("buy milk") == "Buy milk" and r("") == ""


def test_the_ai_must_keep_the_message():
    ok = dictation._looks_right
    assert ok("please send the invoice to sam today", "Please send the invoice to Sam today.")
    assert not ok("please send the invoice to sam today", "Sure! Here is the email: Dear Sam, please find attached")
    assert not ok("please send the invoice to sam today and call the bakery about friday", "Send invoice.")


class _Orch:
    def __init__(self, answer=None, fail=False):
        self.answer, self.fail, self.prompts = answer, fail, []

    async def _small_model(self, prompt, n=300, role="medium", fmt=None, show=None):
        self.prompts.append(prompt)
        if self.fail:
            raise RuntimeError("resting")
        return self.answer


def test_clean_is_instant_unless_you_correct_yourself():
    long = "um so for the meeting tomorrow we need the invoices the price list and uh the new menu for the front"
    o = _Orch("should not be used")
    r = asyncio.run(dictation.clean(o, long, ["Tidewell"]))
    assert r["how"] == "rules" and not o.prompts                     # no AI: instant
    assert r["text"].startswith("So for the meeting tomorrow we need the invoices")


def test_only_the_corrected_sentences_go_to_the_ai():
    text = ("Hey Sam, the flyers are done. Can you check the invoices before noon? Actually make that before 11. "
            "Thanks, talk soon.")
    o = _Orch("Can you check the invoices before 11?")
    r = asyncio.run(dictation.clean(o, text, ["Tidewell"]))
    assert r == {"text": "Hey Sam, the flyers are done. Can you check the invoices before 11? Thanks, talk soon.", "how": "ai"}
    assert "flyers" not in o.prompts[0].split("\n\n")[-1]           # the AI only saw the two sentences
    assert "Tidewell" in o.prompts[0]
    assert asyncio.run(dictation.clean(_Orch(fail=True), text))["how"] == "rules"
    assert asyncio.run(dictation.clean(_Orch("Sure! I'd love to help you plan that."), text))["how"] == "rules"
    assert asyncio.run(dictation.clean(_Orch("x"), "um hello there", style="exact"))["text"] == "um hello there"


def test_lists_go_to_the_ai():
    text = "first we need the flyers second the price sheet and third the welcome email for the clients"
    o = _Orch("We need:\n- the flyers\n- the price sheet\n- the welcome email for the clients")
    assert asyncio.run(dictation.clean(o, text))["how"] == "ai"


def test_names_are_spelled_right():
    w = ["Jaxon", "Tidewell", "greenconnect", "Sam"]
    f = lambda t: dictation.fix_names(t, w)  # noqa: E731
    assert f("Can you check with Jackson about the tide well invoices?") == "Can you check with Jaxon about the Tidewell invoices?"
    assert f("the Green Connect site") == "the GreenConnect site"
    assert f("some of them, said Sam") == "some of them, said Sam"    # "some" isn't "Sam"


def test_known_words_include_the_company_and_your_own(db):
    db.set_setting("dictation_words", ["Sourdough Sunday", "sourdough sunday", "x"])
    assert dictation.known_words(db) == ["Sourdough Sunday"]


def test_dictation_counts_in_the_work_record(db):
    from app import teamcoach, workkit

    workkit.count(db, "dictation")
    workkit.count(db, "dictation")
    rec = teamcoach.record(db)                      # this crashed before "dictation" was a kind of task
    assert "dictation (2)" in rec
    workkit.count(db, "something-new")
    assert "something-new (1)" in teamcoach.record(db)  # an unknown kind never crashes it again


def test_custom_dictation_keys():
    c = dictation.clean_key
    assert c({"mod": "right_option", "label": "Right Option"}) == {"mod": "right_option", "label": "Right Option"}
    assert c({"mods": ["opt", "ctrl"], "code": 49, "label": "x"})["mods"] == ["ctrl", "opt"]
    assert c({"mods": [], "code": 111})                      # F12 on its own is fine
    assert c({"mods": [], "code": 0}) is None                 # a plain letter would block typing
    assert c({"mods": ["shift"], "code": 0}) is None
    assert c({"mods": ["cmd"], "code": 8}) is None            # Command+C is copy
    assert c({"mods": ["ctrl"], "code": 53}) is None          # not Esc
    assert c("junk") is None and c({"mod": "caps"}) is None
