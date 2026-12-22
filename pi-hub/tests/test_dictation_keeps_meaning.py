"""The dictation tidy-up must never change what someone meant."""
import asyncio

import pytest

from app.dictation import clean

SAME = ["The trial period is over on Friday.", "There's a grace period.", "We're launching a new line of candles.",
        "He's the next line cook we should hire.", "I had a colon screening on Tuesday.", "It was very, very good.",
        "I know that that works.", "He had had enough.", "Bye bye!", "If you know, tell me.",
        "My number is 5 5 5 0 1 0 0.", "Go to roxxe.online or email sam@example.com.",
        "Thanks for coming. Never mind that, I'll do it myself.", "Can you please delete that file?",
        "I saved it. Please delete that.", "No, no, no, don't do that."]
FIXED = {"Send it to Sam period then call me": "Send it to Sam. Then call me.",
         "Hi Sam comma how are you question mark": "Hi Sam, how are you?",
         "It's, you know, kind of hard.": "It's kind of hard.",
         "You know, we should go.": "We should go.",
         "Um, I I think the the van is ready.": "I think the van is ready.",
         "Meet at five. Scratch that. Meet at six.": "Meet at six.",
         "Meet at five. Delete that. Meet at six.": "Meet at six.",
         "Call me at 4 pm, I mean, 5.": "Call me at 5 pm.",
         "First point new line second point": "First point\nSecond point."}


@pytest.mark.parametrize("said", SAME)
def test_ordinary_sentences_are_left_alone(said):
    assert asyncio.run(clean(None, said))["text"] == said


@pytest.mark.parametrize("said,typed", FIXED.items())
def test_spoken_commands_still_work(said, typed):
    assert asyncio.run(clean(None, said))["text"] == typed
