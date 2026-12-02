"""Connected plugins: the words that use them, keys checked before saving, nothing sent without a yes."""
import asyncio
import base64

import pytest

from app import connect_chat as cc
from app import connectors as cx


def test_words_to_plugin_actions():
    cases = {
        "check my email": "gmail_check", "do I have any new emails": "gmail_check",
        "search my email for receipts": "gmail_search", "email sam@example.com about lunch": "gmail_write",
        "send an email to Sam saying I'll be late": "gmail_write", "what's on my calendar today": "gcal_list",
        "add dentist to my calendar tomorrow at 3pm": "gcal_add",
        "send a slack message to #general saying I'm running late": "slack_send", "slack #random: hi": "slack_send",
        "what's new in slack #general": "slack_read", "search notion for meeting notes": "notion_search",
        "save to notion: party ideas": "notion_save", "post to discord: game night at 8": "discord_post",
        "what's playing on spotify": "spotify_now", "what are my reminders": "reminders_list",
        "search my notes for wifi": "notes_search"}
    for text, kind in cases.items():
        assert (cc.parse(text) or [None])[0] == kind, text
    for text in ["open mail", "play some drake", "remind me to call mom", "write an email to my teacher", "what is email",
                 "check my homework"]:
        assert cc.parse(text) is None, text


def test_yes_and_no_to_sending():
    for t in ["Send it", "yes send it", "yes", "go ahead", "send"]:
        assert cc.YES_SEND.match(t), t
    for t in ["Keep as draft", "no", "cancel", "not yet", "wait"]:
        assert cc.NO_SEND.match(t) and not cc.YES_SEND.match(t), t


def test_keys_are_checked():
    assert cx.check_token("slack", " xoxp-1234567890-abcdef ") == "xoxp-1234567890-abcdef"
    assert cx.check_token("discord", "https://discord.com/api/webhooks/123/abc-DEF")
    for cid, bad in [("slack", "hello"), ("notion", "abc"), ("discord", "https://evil.example.com/hook")]:
        with pytest.raises(cx.ConnectError):
            cx.check_token(cid, bad)


def test_gmail_message_and_list():
    raw = cx._raw("sam@example.com", "Lunch", "See you at noon")
    msg = base64.urlsafe_b64decode(raw).decode()
    assert "To: sam@example.com" in msg and "Subject: Lunch" in msg
    out = cx.show_emails([{"from": '"Sam Lee" <sam@example.com>', "subject": "Hi", "snippet": "hello there"}], "**New:**")
    assert "**Sam Lee**: Hi" in out
    assert cx.show_emails([], "**New in your Gmail:**") == "New in your Gmail: none."


def test_status_and_google_sign_in_link(monkeypatch):
    store = {"google_client_id": "123.apps.googleusercontent.com"}
    monkeypatch.setattr(cx, "secret_get", lambda n: store.get(n, ""))

    class DB:
        data = {}

        def get_setting(self, k, d=None):
            return self.data.get(k, d)

        def set_setting(self, k, v):
            self.data[k] = v

    db = DB()
    st = {c["id"]: c for c in cx.status(db)}
    assert not st["gmail"]["connected"] and st["gmail"]["google_client"]
    url = cx.google_auth_url("http://127.0.0.1:47391/api/connectors/google/callback")
    assert url.startswith("https://accounts.google.com/") and "code_challenge=" in url and "gmail.compose" in url
    with pytest.raises(cx.ConnectError):  # a made-up sign-in is refused
        asyncio.run(cx.google_finish(db, "not-a-real-state", "code"))
    cx.set_on(db, "spotify", True)
    assert cx.is_on(db, "spotify") and not cx.is_on(db, "gmail")
