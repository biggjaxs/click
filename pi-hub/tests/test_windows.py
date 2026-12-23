"""The Windows key store and wording. The real Credential Manager is only used on Windows."""
import sys

import pytest

from app import macfacts, winvault


@pytest.mark.parametrize("v", ["", "abc", "x" * 2400, "y" * 9000, "12:trick", "\u00e9\U0001f600" * 900])
def test_long_keys_are_split_and_joined(v):
    parts = winvault.split(v)
    assert all(len(p) <= 2560 for p in parts)
    assert winvault.join(lambda i: parts[i] if i < len(parts) else None) == v
    if len(parts) > 1:
        assert winvault.join(lambda i: parts[i] if i == 0 else None) == ""  # half a key is no key


def test_windows_shortcuts():
    assert "Ctrl + C" in macfacts.windows_answer("shortcut to copy") and "Shift + S" in macfacts.windows_answer("take a screenshot")
    assert macfacts.windows_answer("bake bread") is None


@pytest.mark.skipif(sys.platform != "win32", reason="needs Windows")
def test_credential_manager():
    for v in ("short", "z" * 7000):
        winvault.put("selftest", v)
        assert winvault.get("selftest") == v
    winvault.delete("selftest")
    assert winvault.get("selftest") == ""


def test_our_own_word_list_works_like_the_macs(monkeypatch):
    """Windows has no word list: without one, "exit chrome" was 'corrected' to "edit chrome" and nothing happened."""
    import builtins

    from app import language

    real = builtins.open
    monkeypatch.setattr(language, "_DICT", None)
    monkeypatch.setattr(builtins, "open", lambda p, *a, **k: real("/no/such/file" if "share/dict" in str(p) else p, *a, **k))
    assert language.plan("exit chrome")["plan"][0]["skill"] == "quit_app" and len(language._DICT) > 100000
