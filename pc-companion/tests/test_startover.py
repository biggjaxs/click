"""Start over deletes what Roxxe knows, and only with the mark."""
from companion import startover


def _fill(d):
    (d / "Hub" / "uploads").mkdir(parents=True)
    (d / "Hub-old-1").mkdir()
    (d / "web").mkdir()
    for n in ("Hub/click.db", "Hub/uploads/a.txt", "web/Cookies", "settings.json", "memory.key", "companion.log", "ggml-small.bin",
              "click-signing.key", "goodbye.json"):
        (d / n).write_text("x")


def test_only_with_the_mark(tmp_path):
    _fill(tmp_path)
    assert not startover.finish(tmp_path) and (tmp_path / "Hub/click.db").exists()
    (tmp_path / "start-over").write_text("1")
    assert startover.finish(tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["click-signing.key", "ggml-small.bin", "goodbye.json"]
    assert not startover.finish(tmp_path)


def test_a_file_that_wont_delete_never_costs_the_new_setup(tmp_path, monkeypatch):
    _fill(tmp_path)
    (tmp_path / "start-over").write_text("1")
    monkeypatch.setattr(startover.shutil, "rmtree", lambda p, **k: None)  # still in use
    startover.finish(tmp_path)
    assert not (tmp_path / "Hub").exists() and not (tmp_path / "start-over").exists()
    monkeypatch.undo()
    _fill(tmp_path)  # they set it up again
    assert not startover.finish(tmp_path)
    assert (tmp_path / "Hub/click.db").exists() and not (tmp_path / startover.ASIDE).exists()
