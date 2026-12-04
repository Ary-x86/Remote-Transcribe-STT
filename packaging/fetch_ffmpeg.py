"""Download the ffmpeg build that the desktop app bundles, into build/ffmpeg/.

LGPL builds from https://github.com/BtbN/FFmpeg-Builds: static, so they run
on any recent Windows or Linux without extra libraries.
"""

from __future__ import annotations

import io
import shutil
import subprocess
import sys
import tarfile
import urllib.request
import zipfile
from pathlib import Path

RELEASE = "https://github.com/BtbN/FFmpeg-Builds/releases/download/latest"
BUILDS = {
    "linux": "ffmpeg-n9.1-latest-linux64-lgpl-9.1.tar.xz",
    "win32": "ffmpeg-n9.1-latest-win64-lgpl-9.1.zip",
}
WANTED = {"ffmpeg", "ffprobe", "ffmpeg.exe", "ffprobe.exe", "LICENSE.txt"}
OUT = Path(__file__).resolve().parent.parent / "build" / "ffmpeg"


def main() -> int:
    platform = "win32" if sys.platform == "win32" else "linux" if sys.platform.startswith("linux") else None
    if platform is None:
        print(f"No bundled ffmpeg for {sys.platform}.", file=sys.stderr)
        return 1
    name = BUILDS[platform]
    exe = "ffmpeg.exe" if platform == "win32" else "ffmpeg"
    if (OUT / exe).is_file() and (OUT / "SOURCE").read_text(encoding="utf-8").strip() == name:
        print(f"ffmpeg already in {OUT}")
        return 0

    print(f"Downloading {name} ...")
    with urllib.request.urlopen(f"{RELEASE}/{name}", timeout=300) as response:
        archive = response.read()

    shutil.rmtree(OUT, ignore_errors=True)
    OUT.mkdir(parents=True)
    found: set[str] = set()
    if name.endswith(".zip"):
        with zipfile.ZipFile(io.BytesIO(archive)) as zf:
            for info in zf.infolist():
                base = Path(info.filename).name
                if base in WANTED and not info.is_dir():
                    (OUT / base).write_bytes(zf.read(info))
                    found.add(base)
    else:
        with tarfile.open(fileobj=io.BytesIO(archive), mode="r:xz") as tf:
            for member in tf.getmembers():
                base = Path(member.name).name
                if base in WANTED and member.isfile():
                    data = tf.extractfile(member)
                    assert data is not None
                    target = OUT / base
                    target.write_bytes(data.read())
                    target.chmod(0o755)
                    found.add(base)

    missing = {exe, exe.replace("ffmpeg", "ffprobe")} - found
    if missing:
        print(f"The archive had no {', '.join(sorted(missing))}.", file=sys.stderr)
        return 1
    (OUT / "SOURCE").write_text(f"{name}\n", encoding="utf-8")
    version = subprocess.run([str(OUT / exe), "-version"], capture_output=True, text=True, check=True)
    print(version.stdout.splitlines()[0])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
