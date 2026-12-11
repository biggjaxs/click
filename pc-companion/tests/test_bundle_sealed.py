"""A stray empty folder inside a framework's Versions folder breaks Roxxe's signature (and with it the Mac
permissions); it's taken out, and real versions and links are left alone."""
import os

from companion.selfsign import Signer


def make(tmp_path):
    app = tmp_path / "Roxxe.app"
    v = app / "Contents/Frameworks/PySide6/Qt/lib/QtWebEngineCore.framework/Versions"
    (v / "A" / "Resources").mkdir(parents=True)
    (v / "A" / "Resources" / "qtwebengine_resources.pak").write_text("x")
    os.symlink("A", v / "Current")
    return app, v


def test_stray_empty_folder_is_taken_out(tmp_path):
    app, v = make(tmp_path)
    (v / "Resources").mkdir()
    removed = Signer.tidy_frameworks(app)
    assert removed == ["Contents/Frameworks/PySide6/Qt/lib/QtWebEngineCore.framework/Versions/Resources"]
    assert sorted(p.name for p in v.iterdir()) == ["A", "Current"]


def test_clean_framework_untouched(tmp_path):
    app, v = make(tmp_path)
    (v / "5").mkdir()
    (v / "5" / "lib").write_text("x")  # another real version with files: kept
    assert Signer.tidy_frameworks(app) == []
    assert sorted(p.name for p in v.iterdir()) == ["5", "A", "Current"]


def test_lock_and_unlock(tmp_path):
    app, v = make(tmp_path)
    assert Signer.lock_frameworks(app) == 1
    assert (v.stat().st_mode & 0o777) == 0o555
    try:
        (v / "Resources").mkdir()
        made = True
    except PermissionError:
        made = False
    assert not made  # nothing can add a stray folder while locked
    Signer.unlock_frameworks(app)
    assert (v.stat().st_mode & 0o777) == 0o755
