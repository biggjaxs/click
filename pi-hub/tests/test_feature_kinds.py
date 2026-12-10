"""All features: every name in the 'try' and 'open' lists is a real feature, and every 'open' goes to a real page."""
import json
import re
import shutil
import subprocess
from pathlib import Path

import pytest

APP = Path(__file__).resolve().parents[1] / "app" / "static" / "app.js"

SCRIPT = r"""
const src = require('fs').readFileSync(process.argv[2], 'utf8');
const grab = (start, end) => { const i = src.indexOf(start); return src.slice(i, src.indexOf(end, i) + end.length); };
eval(grab('const FEATURES', '\n];').replace('const FEATURES', 'global.FEATURES'));
eval(grab('const FEATURE_TRY', '\n};').replace('const FEATURE_TRY', 'global.FEATURE_TRY'));
eval(grab('const FEATURE_OPEN', '};').replace('const FEATURE_OPEN', 'global.FEATURE_OPEN'));
const titles = src.match(/const titles = (\{[^}]*\})/)[1];
console.log(JSON.stringify({ names: FEATURES.flatMap(([, it]) => it.map(x => [x[0], !!x[2]])),
  tryNames: Object.keys(FEATURE_TRY), open: FEATURE_OPEN, pages: Object.keys(eval('(' + titles + ')')) }));
"""


@pytest.fixture(scope="module")
def data(tmp_path_factory):
    if not shutil.which("node"):
        pytest.skip("node isn't installed")
    f = tmp_path_factory.mktemp("k") / "kinds.js"
    f.write_text(SCRIPT)
    return json.loads(subprocess.run(["node", str(f), str(APP)], capture_output=True, text=True, check=True).stdout)


def test_every_listed_name_is_a_real_feature(data):
    names = {n for n, _ in data["names"]}
    assert not set(data["tryNames"]) - names
    assert not set(data["open"]) - names


def test_open_goes_to_a_real_page(data):
    assert set(data["open"].values()) <= set(data["pages"])


def test_most_features_can_be_tapped(data):
    tappable = [n for n, has in data["names"] if has or n in data["tryNames"] or n in data["open"]]
    assert len(tappable) >= 0.8 * len(data["names"])
