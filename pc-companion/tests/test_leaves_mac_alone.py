"""The tests must never open or control the real apps on the computer they run on (they used to open Music, Downloads and Mail)."""
import asyncio
import subprocess
import sys

import pytest


pytestmark = pytest.mark.skipif(sys.platform != "darwin", reason="the Mac's own commands")


@pytest.mark.parametrize("cmd", [["open", "-a", "Music"], ["osascript", "-e", 'tell application "Mail" to activate'], ["/usr/bin/open", "/tmp"]])
def test_real_apps_are_out_of_reach(cmd):
    r = subprocess.run(cmd, capture_output=True, text=True)
    assert r.returncode == 1 and "tests" in r.stderr

    async def through_asyncio():
        p = await asyncio.create_subprocess_exec(*cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        return p.returncode if p.returncode is not None else await p.wait()
    assert asyncio.run(through_asyncio()) == 1


def test_other_programs_still_run():
    assert subprocess.run([sys.executable, "-c", "print(5)"], capture_output=True, text=True).stdout.strip() == "5"
