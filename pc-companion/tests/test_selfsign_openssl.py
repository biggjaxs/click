"""Another openssl on the computer (Homebrew's) once broke self-signing on GitHub: only macOS's own may be used."""
import os
import subprocess
import sys

import pytest

from companion import selfsign


@pytest.mark.skipif(sys.platform != "darwin", reason="Mac only")
def test_another_openssl_first_on_the_path_does_not_matter(tmp_path, monkeypatch):
    fake = tmp_path / "bin"
    fake.mkdir()
    (fake / "openssl").write_text("#!/bin/sh\necho wrong openssl >&2\nexit 1\n")
    (fake / "openssl").chmod(0o755)
    monkeypatch.setenv("PATH", f"{fake}:{os.environ['PATH']}")
    home = tmp_path / "s"
    home.mkdir()
    s = selfsign.Signer(home)
    try:
        assert len(s.identity()) == 40
    finally:
        subprocess.run(["security", "delete-keychain", str(s.keychain)], capture_output=True)
