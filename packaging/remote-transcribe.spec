# PyInstaller recipe for the desktop builds. Run from the repo root after
# packaging/fetch_ffmpeg.py:
#   pyinstaller --noconfirm --distpath build/dist --workpath build/pyinstaller packaging/remote-transcribe.spec
# Output: build/dist/RemoteTranscribe/ (the app folder the installer and the
# AppImage are made from).

import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

ROOT = Path(SPECPATH).parent
FFMPEG = ROOT / "build" / "ffmpeg"
WINDOWS = sys.platform == "win32"

if not (FFMPEG / ("ffmpeg.exe" if WINDOWS else "ffmpeg")).is_file():
    raise SystemExit("Run packaging/fetch_ffmpeg.py first.")

binaries = [(str(p), "ffmpeg") for p in FFMPEG.iterdir() if p.stem in {"ffmpeg", "ffprobe"}]
datas = [(str(ROOT / "static"), "static"), (str(FFMPEG / "LICENSE.txt"), "ffmpeg")]

a = Analysis(
    [str(ROOT / "packaging" / "launcher.py")],
    pathex=[str(ROOT)],
    binaries=binaries,
    datas=datas,
    # uvicorn picks its protocol and loop modules by name at runtime.
    hiddenimports=collect_submodules("uvicorn") + collect_submodules("app"),
    excludes=["tkinter"],
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="RemoteTranscribe",
    # Windows: no console window; output goes to app.log in the data folder.
    console=not WINDOWS,
    icon=str(ROOT / "packaging" / "icon.ico") if WINDOWS else None,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="RemoteTranscribe", upx=False)
