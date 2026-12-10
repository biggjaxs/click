"""Easy connect: Roxxe spots a service's key in copied text, and only text that looks exactly like one."""
import json
from urllib.parse import parse_qs, urlparse

from app import connectors as c


def test_spots_each_kind_of_key():
    assert c.spot_keys("slack", "token: xoxp-1234567890-1234567890-abcdefABCDEF1234")["slack"].startswith("xoxp-")
    assert c.spot_keys("notion", "ntn_" + "a" * 40) == {"notion": "ntn_" + "a" * 40}
    hook = "https://discord.com/api/webhooks/123456789/abc-DEF_123"
    assert c.spot_keys("discord", f"here {hook} ") == {"discord": hook}
    got = c.spot_keys("gmail", "123-abc.apps.googleusercontent.com")
    assert got == {"google_client_id": "123-abc.apps.googleusercontent.com"}
    assert "google_client_secret" in c.spot_keys("gmail", "GOCSPX-" + "x" * 28)


def test_ignores_ordinary_copied_text():
    for text in ["hello there", "my password is hunter2", "xoxp-short", "https://discord.com/channels/1/2",
                 "secret_", "pick up milk", ""]:
        for cid in c.EASY:
            assert c.spot_keys(cid, text) == {}, (cid, text)


def test_never_takes_another_services_key():
    assert c.spot_keys("notion", "xoxp-1234567890-1234567890-abcdefABCDEF1234") == {}
    assert c.spot_keys("slack", "ntn_" + "a" * 40) == {}


def test_slack_link_builds_the_app_with_the_right_permissions():
    url = c.EASY["slack"]["open"][0]
    manifest = json.loads(parse_qs(urlparse(url).query)["manifest_json"][0])
    assert set(manifest["oauth_config"]["scopes"]["user"]) >= {"chat:write", "channels:history"}


def test_every_easy_service_is_a_real_connector_with_steps():
    for cid, plan in c.EASY.items():
        assert cid in c.CONNECTORS and plan["steps"] and plan["find"]
