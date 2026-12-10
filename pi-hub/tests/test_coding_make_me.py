"""'make me a ___': anything you'd build is coded (an app that opens in Safari); lookalikes are left alone."""
import pytest

from app import coding

BUILD = ["make me a calculator", "make me a timer", "make me a to do list", "make me a todo list", "make me a game",
         "make me a stopwatch", "make me a clock", "make me a budget tracker", "make me a password generator",
         "make me a tic tac toe game", "make me a flashcard app", "make me a drawing app", "make me a piano",
         "make me a weather app", "make me a random number generator", "make me a countdown to christmas",
         "make me a habit tracker", "make me an app that tracks my workouts", "make me a chat app", "make me a typing test",
         "build me a todo app", "write me a game", "make me a unit converter", "make me a dice roller", "make me a metronome",
         "can you make me a tip calculator", "make me a music player", "make me a reaction time game", "code a snake game",
         "make me a pomodoro timer", "create a chatbot", "make me a soundboard", "make me a simple drum machine",
         "make me a word counter", "make me a study planner", "make me a whiteboard"]
LEAVE = ["make me a grocery list", "make me a practice test for biology", "make me a study plan", "make me a sandwich",
         "make me a playlist", "make an app", "make me a list of movies", "make me a poster", "make a video about clocks",
         "make me a schedule for tomorrow", "make me laugh", "make me a reminder"]


@pytest.mark.parametrize("text", BUILD)
def test_builds_it(text):
    assert coding.wants(text) == "web", text


@pytest.mark.parametrize("text", LEAVE)
def test_leaves_lookalikes_alone(text):
    assert coding.wants(text) is None, text
