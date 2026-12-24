# PyInstaller recipe for Roxxe on Linux (a folder with the program "roxxe"; packaging/linux/make-deb.sh makes the installer).
# Not inside yet: Roxxe's own engine and the video maker (both are built for Macs). Answers run on Ollama.
import json
import os
import time
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules

HERE = Path(SPECPATH)
ROOT = HERE.parent
HUB, COMP, SHARED, ENGINE = ROOT / "pi-hub", ROOT / "pc-companion", ROOT / "shared", ROOT / "engine"
# Software Update: which build this is
_stamp = HERE.parent / "build" / "roxxe-build.json"
_stamp.parent.mkdir(exist_ok=True)
_stamp.write_text(json.dumps({"build": int(os.environ.get("GITHUB_RUN_NUMBER", "0")), "built": int(time.time())}))
datas = [(str(_stamp), "."), (str(HUB / "app" / "static"), "app/static"), (str(HUB / "config"), "config")]
binaries = []
whisper = HERE / "bin" / "whisper-cli"
if whisper.exists():
    binaries.append((str(whisper), "bin"))
hiddenimports = (["app.main", "click_protocol", "click_protocol.tls", "click_protocol.winfix", "click_protocol.computer", "click_protocol.places", "regex", "multipart", "python_multipart",
                  "sqlcipher3", "sqlcipher3.dbapi2", "pynput.keyboard._xorg", "pynput.mouse._xorg", "secretstorage", "jeepney", "zstandard"]
                 + collect_submodules("app") + collect_submodules("companion") + collect_submodules("click_engine")
                 + collect_submodules("uvicorn") + collect_submodules("websockets") + collect_submodules("zeroconf"))
for pkg in ("certifi", "ddgs", "pypdf", "docx", "openpyxl", "pynput", "Xlib", "sounddevice", "HersheyFonts", "youtube_transcript_api", "sympy", "mpmath",
            "rapidocr_onnxruntime", "onnxruntime", "tzdata", "tzlocal", "secretstorage", "jeepney", "zstandard"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception as exc:  # noqa: BLE001
        print("skip", pkg, exc)
a = Analysis([str(COMP / "click_app.py")], pathex=[str(COMP), str(HUB), str(SHARED), str(ENGINE)], binaries=binaries, datas=datas,
             hiddenimports=hiddenimports, excludes=["tkinter", "matplotlib", "IPython", "jupyter", "pytest"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [("X utf8=1", None, "OPTION")], exclude_binaries=True, name="roxxe", debug=False, strip=False, upx=False,
          console=False)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="roxxe")
