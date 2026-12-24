# PyInstaller recipe for Roxxe on Windows (a folder with Roxxe.exe; packaging/windows/Roxxe.iss makes the installer).
# Built by .github/workflows/build-windows.yml:  pyinstaller --noconfirm packaging/Roxxe-windows.spec
# Not inside yet: Roxxe's own engine and the video maker (both are built for Macs). Answers run on Ollama.
import json
import os
import re
import time
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules
from PyInstaller.utils.win32.versioninfo import (FixedFileInfo, StringFileInfo, StringStruct, StringTable, VarFileInfo, VarStruct,
                                                 VSVersionInfo)

HERE = Path(SPECPATH)
ROOT = HERE.parent
HUB, COMP, SHARED, ENGINE = ROOT / "pi-hub", ROOT / "pc-companion", ROOT / "shared", ROOT / "engine"

# Software Update: which build this is
_stamp = HERE.parent / "build" / "roxxe-build.json"
_stamp.parent.mkdir(exist_ok=True)
_stamp.write_text(json.dumps({"build": int(os.environ.get("GITHUB_RUN_NUMBER", "0")), "built": int(time.time())}))
datas = [(str(_stamp), "."), (str(HUB / "app" / "static"), "app/static"), (str(HUB / "config"), "config")]
binaries = []
whisper = HERE / "bin" / "whisper-cli.exe"  # offline speech engine, built by the workflow
if whisper.exists():
    binaries.append((str(whisper), "bin"))
hiddenimports = (["app.main", "click_protocol", "click_protocol.tls", "click_protocol.winfix", "click_protocol.computer", "click_protocol.places", "regex", "multipart", "python_multipart",
                  "sqlcipher3", "sqlcipher3.dbapi2", "pynput.keyboard._win32", "pynput.mouse._win32"]
                 + collect_submodules("app") + collect_submodules("companion") + collect_submodules("click_engine")
                 + collect_submodules("uvicorn") + collect_submodules("websockets") + collect_submodules("zeroconf"))
for pkg in ("certifi", "ddgs", "pypdf", "docx", "openpyxl", "pynput", "sounddevice", "_sounddevice_data", "HersheyFonts", "youtube_transcript_api",
            "sympy", "mpmath", "pywinauto", "comtypes", "pycaw", "rapidocr_onnxruntime", "onnxruntime", "tzdata", "tzlocal"):
    try:
        d, b, h = collect_all(pkg)
        datas += d
        binaries += b
        hiddenimports += h
    except Exception as exc:  # noqa: BLE001
        print("skip", pkg, exc)

VERSION = re.search(r'__version__ = "([^"]+)"', (COMP / "companion" / "__init__.py").read_text(encoding="utf-8")).group(1)
nums = tuple(int(x) for x in (VERSION.split(".") + ["0"] * 4)[:4])
info = VSVersionInfo(
    ffi=FixedFileInfo(filevers=nums, prodvers=nums),
    kids=[StringFileInfo([StringTable("040904B0", [StringStruct("FileDescription", "Roxxe"), StringStruct("ProductName", "Roxxe"),
                                                   StringStruct("FileVersion", VERSION), StringStruct("ProductVersion", VERSION),
                                                   StringStruct("OriginalFilename", "Roxxe.exe")])]),
          VarFileInfo([VarStruct("Translation", [1033, 1200])])])

a = Analysis([str(COMP / "click_app.py")], pathex=[str(COMP), str(HUB), str(SHARED), str(ENGINE)], binaries=binaries, datas=datas,
             hiddenimports=hiddenimports, excludes=["tkinter", "matplotlib", "IPython", "jupyter", "pytest"], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [("X utf8=1", None, "OPTION")],  # every text file is UTF-8, like on a Mac
          exclude_binaries=True, name="Roxxe", debug=False, strip=False, upx=False, console=False,
          icon=str(HERE / "Roxxe.ico"), version=info)
coll = COLLECT(exe, a.binaries, a.datas, strip=False, upx=False, name="Roxxe")
