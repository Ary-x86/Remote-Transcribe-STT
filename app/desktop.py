"""Desktop launcher: what the Windows app and the Linux AppImage run.

Settings and history go to a per-user folder, the ffmpeg bundled with the
app is used, and the server starts on this computer only (localhost) and
opens the browser. Starting the app again while it runs just opens the
browser again. Quit in the app stops it (or Ctrl+C when it was started from
a terminal).

On first start there are no API keys yet; the app asks for them in the
browser and saves them to the settings file.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

APP_ID = "remote-transcribe"
DEFAULT_PORT = 8080
PORT_TRIES = 20
LOG_LIMIT_BYTES = 2_000_000
STARTUP_TIMEOUT_SECONDS = 60


def user_paths() -> tuple[Path, Path]:
    """(settings file, data folder) for this user."""
    home = Path.home()
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA") or home / "AppData" / "Local") / "RemoteTranscribe"
        return base / "settings.env", base / "data"
    if sys.platform == "darwin":
        base = home / "Library" / "Application Support" / "RemoteTranscribe"
        return base / "settings.env", base / "data"
    config = Path(os.environ.get("XDG_CONFIG_HOME") or home / ".config") / APP_ID
    data = Path(os.environ.get("XDG_DATA_HOME") or home / ".local" / "share") / APP_ID
    return config / "settings.env", data


def bundle_dir() -> Path:
    """Where the app's own files are: the unpacked bundle, or the checkout."""
    return Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))


def instance_id(data_dir: Path) -> str:
    """Tells this user's desktop app apart from any other copy on a port."""
    return hashlib.sha256(str(data_dir.resolve()).encode()).hexdigest()[:16]


# --------------------------------------------------------------------------- environment

def prepare_environment(settings_file: Path, data_dir: Path) -> None:
    """Point the app at the per-user files and the bundled ffmpeg.

    Runs before app.config is imported, so these count as real environment
    variables, which a value in settings.env can't override. DATA_DIR is the
    exception: it is left alone when settings.env sets it.
    """
    os.environ.setdefault("ENV_FILE", str(settings_file))
    if not _file_sets(settings_file, "DATA_DIR"):
        os.environ.setdefault("DATA_DIR", str(data_dir))
    os.environ["RT_INSTANCE"] = instance_id(Path(os.environ["DATA_DIR"]).expanduser())

    ffmpeg_dir = bundle_dir() / "ffmpeg"
    if ffmpeg_dir.is_dir():
        os.environ["PATH"] = str(ffmpeg_dir) + os.pathsep + os.environ.get("PATH", "")

    # The frozen app points LD_LIBRARY_PATH at its own libraries. Programs it
    # starts (the browser opener, openssl) need the system's instead.
    if sys.platform.startswith("linux") and getattr(sys, "frozen", False):
        original = os.environ.pop("LD_LIBRARY_PATH_ORIG", None)
        if original:
            os.environ["LD_LIBRARY_PATH"] = original
        else:
            os.environ.pop("LD_LIBRARY_PATH", None)


def _file_sets(path: Path, name: str) -> bool:
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return False
    for raw in lines:
        key, sep, value = raw.strip().partition("=")
        if sep and key.strip() == name and value.strip() and not raw.lstrip().startswith("#"):
            return True
    return False


def redirect_output(data_dir: Path) -> Path | None:
    """With no terminal attached, keep the server's output in a log file."""
    if sys.stdout is not None and sys.stdout.isatty():
        return None
    data_dir.mkdir(parents=True, exist_ok=True)
    log = data_dir / "app.log"
    try:
        if log.stat().st_size > LOG_LIMIT_BYTES:
            log.replace(log.with_suffix(".log.1"))
    except OSError:
        pass
    stream = open(log, "a", encoding="utf-8", buffering=1)  # noqa: SIM115 - lives as long as the app
    stream.write(f"\n--- started {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")
    sys.stdout = sys.stderr = stream
    return log


def show_error(message: str) -> None:
    print(f"error: {message}", file=sys.stderr, flush=True)
    title = "Remote Transcribe"
    if sys.platform == "win32":
        import ctypes

        ctypes.windll.user32.MessageBoxW(None, message, title, 0x10)
        return
    for command in (
        ["zenity", "--error", f"--title={title}", f"--text={message}", "--no-markup"],
        ["kdialog", "--title", title, "--error", message],
        ["notify-send", "--urgency=critical", title, message],
    ):
        if shutil.which(command[0]):
            subprocess.run(command, check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            return


# --------------------------------------------------------------------------- port

def probe(port: int) -> dict | None:
    """The health answer of whatever runs on the port, if it's this app."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=1) as response:
            answer = json.load(response)
    except (OSError, ValueError):
        return None
    return answer if isinstance(answer, dict) and answer.get("app") == APP_ID else None


def port_free(port: int) -> bool:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        if sys.platform != "win32":
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("127.0.0.1", port))
        except OSError:
            return False
    return True


def choose_port(first: int, instance: str) -> tuple[int, bool]:
    """(port, already running). Reuses this app if it's up, else the first free port."""
    free: int | None = None
    for port in range(first, first + PORT_TRIES):
        answer = probe(port)
        if answer is not None and answer.get("instance") == instance:
            return port, True
        if free is None and answer is None and port_free(port):
            free = port
    if free is None:
        raise RuntimeError(
            f"Ports {first}–{first + PORT_TRIES - 1} are all in use. "
            "Close something that uses them, or start with --port."
        )
    return free, False


def open_when_ready(url: str, port: int) -> None:
    deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
    while time.monotonic() < deadline:
        if probe(port) is not None:
            webbrowser.open(url)
            return
        time.sleep(0.3)


# --------------------------------------------------------------------------- main

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="RemoteTranscribe", description="Remote Transcribe desktop app")
    parser.add_argument("--port", type=int, default=int(os.environ.get("PORT") or DEFAULT_PORT),
                        help=f"port to use (default {DEFAULT_PORT}, or the next free one)")
    parser.add_argument("--no-browser", action="store_true", help="don't open the browser")
    args = parser.parse_args(argv)

    settings_file, data_dir = user_paths()
    prepare_environment(settings_file, data_dir)
    log = redirect_output(Path(os.environ["DATA_DIR"]).expanduser())

    try:
        port, running = choose_port(args.port, os.environ["RT_INSTANCE"])
    except RuntimeError as exc:
        show_error(str(exc))
        return 1
    url = f"http://localhost:{port}"
    if running:
        print(f"Remote Transcribe is already running at {url}")
        if not args.no_browser:
            webbrowser.open(url)
        return 0

    # Imported only now: app.config reads the environment prepared above.
    import uvicorn

    from .config import StartupError, check_ffmpeg, get_settings
    from .main import app

    try:
        check_ffmpeg()
        get_settings()
    except (StartupError, OSError) as exc:
        show_error(f"Remote Transcribe can't start.\n\n{exc}")
        return 1

    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="info"))
    app.state.quit = lambda: setattr(server, "should_exit", True)

    print(f"Remote Transcribe {_version()} on {url}")
    print(f"  settings: {os.environ['ENV_FILE']}")
    print(f"  history:  {os.environ['DATA_DIR']}")
    print("  Stop it with Quit in the app" + (", or Ctrl+C here." if log is None else "."))
    if not args.no_browser:
        threading.Thread(target=open_when_ready, args=(url, port), daemon=True).start()

    server.run()
    if not server.started:
        show_error(f"Remote Transcribe could not start on port {port}."
                   + (f"\n\nDetails are in {log}" if log else ""))
        return 1
    return 0


def _version() -> str:
    from . import __version__

    return __version__


if __name__ == "__main__":
    raise SystemExit(main())
