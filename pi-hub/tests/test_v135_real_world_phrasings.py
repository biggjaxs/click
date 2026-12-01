"""v1.35: 100+ ways people really ask (typos, slang, half sentences, no punctuation), each checked to reach the right
part of Roxxe. If one of these breaks, a normal person's request would go to the wrong place."""
import pytest

from app import assist, guides, imagine, language, termlesson, think, weather


def plan_skills(text):
    p = language.plan(text, language.DialogState())
    return [s["skill"] for s in p["plan"]] if p else []


def lands(text):
    """Roughly where Roxxe sends this (the order the chat checks things in)."""
    if weather.is_weather(text):
        return "weather"
    if think.fact_answer(text, ["my favorite color is green", "My name is Jaxon", "My dog's name is Biscuit"]) \
            or think.asks_about_me(text):
        return "memory"
    if imagine.parse_homework(text):
        return "homework"
    if termlesson.find(text):
        return "terminal_lesson"
    a = assist.which(text)
    if a:
        return "assist:" + a
    if imagine.is_goal(text):
        return "plan"
    if think.day_riddle(text):
        return "day_math"
    skills = plan_skills(text)
    if skills:
        return "do:" + skills[-1]
    if guides.find(text):
        return "lesson"
    return "chat"


CASES = [
    # music (typos, slang, half sentences)
    ("play drake", "do:play_music"), ("can u put on sum drake", "do:play_music"), ("play gods plan", "do:play_music"),
    ("put on my school playlist", "do:play_music"), ("play somthin by benson boone", "do:play_music"),
    ("throw on some music", "do:music_control"), ("pause", "do:music_control"), ("pause the music", "do:music_control"),
    ("skip this song", "do:music_control"), ("next song pls", "do:music_control"), ("stop the music", "do:music_control"),
    ("play lie by nf", "do:play_music"), ("play some jazz", "do:play_music"), ("play my favorite songs", "do:play_music"),
    ("turn it up", "do:volume"), ("turn the volume down", "do:volume"), ("mute", "do:volume"),
    # apps, notes, reminders, email
    ("open calculator", "do:open_app"), ("open safari", "do:open_app"), ("can you open notes", "do:open_app"),
    ("close it", "chat"), ("quit safari", "do:quit_app"),
    ("make a note that says buy milk", "do:new_note"), ("new note called groceries", "do:new_note"),
    ("remind me to call mom tomorrow at 5pm", "do:reminder"), ("remind me to do hw at 7", "do:reminder"),
    ("set a timer for 10 minutes", "do:reminder"), ("write an email to my teacher saying ill be late", "do:email_draft"),
    ("text mom im on my way", "do:send_message"),
    # settings
    ("turn on dark mode", "do:dark_mode"), ("make the screen brighter", "do:brightness"), ("turn off wifi", "do:wifi"),
    ("take a screenshot", "do:screenshot"),
    # memory
    ("whats my name", "memory"), ("whats my favrite color", "memory"), ("wat is my dogs name", "memory"),
    ("do u know my name", "memory"), ("how old am i", "memory"), ("whats my favorite food", "memory"),
    # weather
    ("wats the wether tmrw", "weather"), ("is it gonna rain today", "weather"), ("do i need a jacket", "weather"),
    ("whats the forcast for friday", "weather"), ("how cold is it outside", "weather"),
    ("weather in chicago tomorrow", "weather"),
    # lessons
    ("show me how to make a new folder", "lesson"), ("how do i take a screenshot", "lesson"),
    ("how do i send an email", "lesson"), ("teach me how to make a note", "lesson"),
    ("how do i turn on dark mode", "lesson"), ("how do i change my wallpaper", "lesson"),
    ("show me how to empty the trash", "lesson"), ("how do i connect to wifi", "lesson"),
    ("how do i bookmark a website in safari", "lesson"),
    ("show me how to use the terminal", "terminal_lesson"), ("how do i list my files in terminal", "terminal_lesson"),
    ("how do i make a folder in terminal", "terminal_lesson"), ("teach me the command line", "terminal_lesson"),
    # homework
    ("do my homework in textedit", "homework"), ("can u do my hw in notes", "homework"),
    ("do my homework with the pen in goodnotes", "homework"), ("help me with my homework", "homework"),
    # digital brain helpers
    ("what did i copy earlier", "assist:clipboard"), ("what tabs did i forget", "assist:tabs"),
    ("that article i was reading yesterday", "assist:tabs"), ("find my resume", "assist:search"),
    ("where is my essay", "assist:search"), ("is my mac backed up", "assist:backup"),
    ("how much time did i spend on my computer today", "assist:time"),
    ("everything about my roxxe project", "assist:graph"), ("talk like a pirate from now on", "assist:style"),
    ("talk normal again", "assist:style"), ("go back to normal", "assist:style"),
    ("research the best budget laptops for students", "assist:research"),
    ("what app should i use to edit videos", "assist:software"),
    # big goals
    ("help me start a dropshipping business", "plan"), ("help me plan a birthday party", "plan"),
    ("i want to start a youtube channel", "plan"),
    # exact math and days
    ("Monday is two days after which day?", "day_math"), ("what day is 3 days after friday", "day_math"),
    # plain chat (must NOT trigger an action)
    ("what is the capital of france", "chat"), ("explain photosynthesis like im 10", "chat"),
    ("why is the sky blue", "chat"), ("tell me a joke", "chat"), ("what is terminal velocity", "chat"),
    ("i want to talk like a pro gamer someday", "assist:style"), ("what does a pirate talk like", "chat"),
    ("how do pianos work", "chat"), ("who won the last super bowl", "chat"),
    ("yo can u help me wit sumthin real quick", "chat"), ("i'm bored", "chat"),
    ("what is whether or not", "chat"), ("is it bad to leave my laptop plugged in", "chat"),
    # more everyday wordings
    ("yo whats the weather like", "weather"), ("remind me 2 call grandma at 6", "do:reminder"),
    ("play blinding lights by the weeknd", "do:play_music"), ("lock my screen", "do:lock_screen"),
    ("turn the brightness down", "do:brightness"), ("whats 15 percent of 80", "chat"),
    ("find the task pdf", "assist:search"), ("what was that website i was on", "assist:tabs"),
    ("new note called groceries", "do:new_note"), ("a note saying call the dentist", "do:new_note"),
    ("open spotify", "do:open_app"), ("shuffle my music", "do:play_music"),
    ("pls remind me to feed the dog tmrw morning", "do:reminder"), ("put on my kpop demon hunters playlist", "do:play_music"),
    ("how do i use excel", "lesson"), ("show me how to send a text", "lesson"),
    ("whats my dog name", "memory"), ("where do i live", "memory"),
    ("explain how wifi works", "chat"), ("tell me a fun fact", "chat"),
]


@pytest.mark.parametrize("text,where", CASES)
def test_real_world_phrasing_lands_in_the_right_place(text, where):
    assert lands(text) == where


def test_there_are_over_100_phrasings():
    assert len(CASES) >= 100
