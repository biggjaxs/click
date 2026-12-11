"""Homework and quizzes on screen are recognised however a student asks, and other requests are left alone."""
import pytest

from app import imagine

YES = ['help me with my homework', 'can you help me with this homework', 'look at my homework', 'here is my homework', "here's my math homework", 'this is my homework can you help', 'can you see my homework', 'help me with this quiz', 'i have a quiz pulled up help me', "what's the answer to this question", 'what are the answers to these questions', 'answer the questions on my screen', 'can you do my math worksheet', 'help me with question 3', 'how do i do number 4', 'whats the answer to number 2 on my screen', 'i need help with my assignment', 'can you help me with my english assignment', 'solve these problems', 'do the questions on the screen', 'read my homework and tell me the answers', 'help with my canvas quiz', 'i have homework on my screen', 'help me with the practice test', 'can you check my homework', 'go over my worksheet with me', 'the questions are on my screen', 'my quiz is pulled up', 'explain number 5', 'solve question 2', 'what is the correct answer for this one question', 'i got a google forms quiz open', 'help me with these equations', 'i need help on this science worksheet']
NO = ['quiz me on chapter 5', 'help me study for my test', 'help me study for this quiz', 'make a quiz about dogs', 'make me a worksheet on fractions', 'what are good questions to ask in an interview', "what's the answer to life", 'how do i do a backflip', 'help me with this email', 'check my email', 'look at my screen', 'i have a test tomorrow', 'run the tests', 'write unit tests for this code', 'make flashcards from this', 'what is 5 times 6', 'tell me a bedtime story', 'what is a platypus', 'ask me some questions about history', 'help me write an essay about my summer']


@pytest.mark.parametrize("q", YES)
def test_homework_asks(q):
    assert imagine.parse_homework(q), q


@pytest.mark.parametrize("q", NO)
def test_not_homework(q):
    assert not imagine.parse_homework(q), q


def test_each_question_knows_its_instruction():
    page = ("Name: ________   Date: ______\nSpanish 1 - Homework 7\nTranslate into Spanish:\n1. Good morning\n2. Where is the "
            "library?\nPart B: Define each word.\n3. photosynthesis\n4. habitat\nAnswers:\n")
    told = imagine.question_instructions(page)
    assert told == {"1": "Translate into Spanish", "2": "Translate into Spanish", "3": "Part B: Define each word.",
                    "4": "Part B: Define each word."}
    assert imagine.with_instruction("Good morning", told["1"]) == "Translate into Spanish: Good morning"


def test_plain_numbered_questions_have_no_instruction():
    assert imagine.question_instructions("Algebra HW\n1. Solve 2x = 4\n2. What is 3+3?") == {}
