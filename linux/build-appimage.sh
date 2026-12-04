#!/usr/bin/env bash
# Builds the Linux desktop app as one AppImage file:
#   build/dist/RemoteTranscribe-<version>-x86_64.AppImage
#
# Bundles Python, the app and ffmpeg, so it runs without installing anything.
# Needs python3 (3.10+) with venv and an internet connection for the
# dependencies, ffmpeg and appimagetool. Run from anywhere:
#   linux/build-appimage.sh            (PYTHON=python3.12 to pick the Python)
#
# Build on the oldest distro you want to support: the result runs on systems
# with the same or a newer glibc. The release workflow uses Ubuntu 22.04.

set -euo pipefail

ROOT="$(cd "$(dirname "$(readlink -f "${BASH_SOURCE[0]}")")/.." && pwd)"
PYTHON="${PYTHON:-python3}"
BUILD="$ROOT/build"
APPDIR="$BUILD/AppDir"
TOOL="$BUILD/appimagetool-x86_64.AppImage"
TOOL_URL="https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"

cd "$ROOT"
VERSION="$("$PYTHON" -c 'import app; print(app.__version__)')"
OUT="$BUILD/dist/RemoteTranscribe-$VERSION-x86_64.AppImage"

echo "==> Python environment"
if [[ ! -x "$BUILD/venv/bin/python" ]]; then
    "$PYTHON" -m venv "$BUILD/venv"
fi
"$BUILD/venv/bin/python" -m pip install --quiet --upgrade pip
"$BUILD/venv/bin/python" -m pip install --quiet -r requirements.txt pyinstaller

echo "==> ffmpeg"
"$BUILD/venv/bin/python" packaging/fetch_ffmpeg.py

echo "==> PyInstaller"
"$BUILD/venv/bin/pyinstaller" --noconfirm --log-level WARN \
    --distpath "$BUILD/dist" --workpath "$BUILD/pyinstaller" packaging/remote-transcribe.spec

echo "==> AppDir"
rm -rf "$APPDIR"
mkdir -p "$APPDIR/usr/lib"
cp -a "$BUILD/dist/RemoteTranscribe" "$APPDIR/usr/lib/remote-transcribe"
cp packaging/icon.png "$APPDIR/remote-transcribe.png"
cp packaging/icon.png "$APPDIR/.DirIcon"

cat > "$APPDIR/AppRun" <<'APPRUN'
#!/bin/sh
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib/remote-transcribe/RemoteTranscribe" "$@"
APPRUN
chmod +x "$APPDIR/AppRun"

cat > "$APPDIR/remote-transcribe.desktop" <<DESKTOP
[Desktop Entry]
Type=Application
Name=Remote Transcribe
GenericName=Speech to text
Comment=Record or upload audio and get a transcript
Exec=RemoteTranscribe
Icon=remote-transcribe
Terminal=false
Categories=AudioVideo;Audio;
Keywords=transcribe;whisper;speech;stt;dictation;groq;
X-AppImage-Version=$VERSION
DESKTOP

echo "==> appimagetool"
if [[ ! -x "$TOOL" ]]; then
    curl -fsSL -o "$TOOL" "$TOOL_URL"
    chmod +x "$TOOL"
fi
rm -f "$OUT"
# Extract-and-run: works where FUSE isn't available, like CI containers.
ARCH=x86_64 APPIMAGE_EXTRACT_AND_RUN=1 "$TOOL" --no-appstream "$APPDIR" "$OUT"

echo
echo "Built $OUT ($(du -h "$OUT" | cut -f1))"
