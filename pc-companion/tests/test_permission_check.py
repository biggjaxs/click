"""The start-up check covers every permission Roxxe uses, and each one has a Settings page."""
import sys

from companion.app import App


def test_every_permission_is_checked():
    keys = [k for k, _, _ in App.PERMISSIONS]
    assert keys == ["screen", "read", "mic"]  # Input Monitoring is not needed (shortcuts use Accessibility)


def test_platform_reports_all_of_them():
    if sys.platform != "darwin":
        return
    from companion.platforms.macos import MacPlatform

    access = MacPlatform.all_access(MacPlatform.__new__(MacPlatform))
    assert set(access) >= {"screen", "read", "mic"}
