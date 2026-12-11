#!/bin/zsh
# Install a freshly built Roxxe.app into /Applications, signed with this Mac's own Roxxe key, so macOS
# keeps its Screen Recording / Accessibility permissions across every rebuild (they're remembered by the key).
# Usage: tools/install-local.sh path/to/Roxxe.app
set -e
SRC="${1:?give the built Roxxe.app}"
HERE="${0:A:h}/.."
for p in $(pgrep -f "MacOS/Roxx[e]$") $(pgrep -f "click_app[.]py"); do kill $p 2>/dev/null || true; done
sleep 1.5
[ -d /Applications/Roxxe.app ] && chmod -R u+w /Applications/Roxxe.app  # signed copies are part read-only
rm -rf /Applications/Roxxe.app
ditto "$SRC" /Applications/Roxxe.app
PYTHONPATH="$HERE/pc-companion:$HERE/shared" "$HERE/pc-companion/.venv/bin/python" - <<'PY'
from pathlib import Path
from companion import config
from companion.selfsign import Signer
Signer(config.config_dir()).sign(Path("/Applications/Roxxe.app"))
print("signed with this Mac's Roxxe key")
PY
codesign -d -r- /Applications/Roxxe.app 2>&1 | grep designated
open /Applications/Roxxe.app
