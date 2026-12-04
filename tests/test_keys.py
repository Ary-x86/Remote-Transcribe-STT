"""Offline checks for entering API keys in the app, Quit, and the desktop launcher.

Runs the real FastAPI app against a throwaway settings file and data folder.
Groq is never contacted: the key check is replaced with a stub.
"""

from __future__ import annotations

import os
import socket
import stat
import sys
import tempfile
import threading
import time
from pathlib import Path

TMP = Path(tempfile.mkdtemp(prefix="rt-keys-test-"))
ENV_PATH = TMP / "config" / "settings.env"
ENV_PATH.parent.mkdir()
ENV_PATH.write_text("# my settings\nLLM_MODEL=custom-model\n\nGROQ_API_KEY=\n", encoding="utf-8")

# Must happen before app.config is imported: it snapshots the environment.
for name in ("GROQ_API_KEY", "ELEVENLABS_API_KEY", "APP_PASSWORD", "ALLOW_KEY_EDITING",
             "PHONE_ACCESS", "DATA_DIR", "ENV_FILE"):
    os.environ.pop(name, None)
os.environ["ENV_FILE"] = str(ENV_PATH)
os.environ["DATA_DIR"] = str(TMP / "data")

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fastapi.testclient import TestClient  # noqa: E402

from app import desktop, keys  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.main import app, registry  # noqa: E402

failures: list[str] = []
GOOD_KEY = "gsk_" + "A1b2C3d4" * 6
ELEVEN_KEY = "sk_" + "0123456789abcdef" * 3


def check(label: str, condition: bool, detail: object = "") -> None:
    if condition:
        print(f"  PASS  {label}")
    else:
        print(f"  FAIL  {label} {detail}")
        failures.append(label)


checked_keys: list[str] = []


async def fake_check(value: str) -> bool | None:
    checked_keys.append(value)
    return {"gsk_rejected_rejected_rejected": False, "gsk_offline_offline_offline_": None}.get(value, True)


keys.check_groq_key = fake_check
JSON = {"Content-Type": "application/json"}


def local_client(**kwargs) -> TestClient:
    return TestClient(app, base_url="http://localhost:8080", client=("127.0.0.1", 50000), **kwargs)


def test_env_file_writing() -> None:
    print("\nkeys: writing the settings file")
    path = TMP / "write" / ".env"
    keys.write_env_value(path, "GROQ_API_KEY", "abc")
    check("creates a missing file", path.read_text().splitlines()[-1] == "GROQ_API_KEY=abc")
    path.write_text("# note\nA=1\nGROQ_API_KEY=old\nB=2\n#GROQ_API_KEY=commented\nGROQ_API_KEY=dupe\n")
    keys.write_env_value(path, "GROQ_API_KEY", "new")
    lines = path.read_text().splitlines()
    check("replaces in place, keeps the rest",
          lines[:4] == ["# note", "A=1", "GROQ_API_KEY=new", "B=2"], lines)
    check("keeps comments", "#GROQ_API_KEY=commented" in lines)
    check("blanks a later duplicate", "GROQ_API_KEY=dupe" not in lines)
    if os.name == "posix":
        check("file is private (0600)", stat.S_IMODE(path.stat().st_mode) == 0o600)
    check("no temp files left", sorted(p.name for p in path.parent.iterdir()) == [".env"])

    for bad in ["", "short", "has space in it 1234567", 'quote"quote"quote"quote', "x" * 401,
                "ünïcödé_ünïcödé_ünïcödé", "line\nbreak_line_break_line"]:
        try:
            keys.clean_value(bad)
            check(f"rejects {bad[:12]!r}", False)
        except ValueError:
            check(f"rejects {bad[:12]!r}", True)
    check("accepts a real-looking key", keys.clean_value(f"  {GOOD_KEY}\n") == GOOD_KEY)
    check("masks keys", keys.mask(GOOD_KEY) == "gsk_…C3d4" and keys.mask("short") == "•" * 8)


def test_endpoints() -> None:
    print("\nkeys: API from this computer")
    with local_client() as client:
        data = client.get("/api/keys").json()
        check("editable from localhost", data["editable"] is True, data)
        check("nothing set yet", [k["set"] for k in data["keys"]] == [False, False])
        settings = client.get("/api/settings").json()
        check("settings say keys are editable", settings["keys_editable"] is True)
        check("no Quit outside the desktop app", settings["can_quit"] is False)
        check("health names the app", client.get("/healthz").json()["app"] == "remote-transcribe")

        r = client.put("/api/keys/groq", json={"value": "short"})
        check("too-short key refused", r.status_code == 400, r.text)
        r = client.put("/api/keys/groq", json={"value": "gsk_rejected_rejected_rejected"})
        check("key Groq rejects is refused", r.status_code == 400 and "didn't accept" in r.text, r.text)
        check("refused key not saved", "rejected" not in ENV_PATH.read_text())
        r = client.put("/api/keys/nope", json={"value": GOOD_KEY})
        check("unknown key is 404", r.status_code == 404)

        r = client.put("/api/keys/groq", json={"value": GOOD_KEY})
        check("good key saved", r.status_code == 200 and r.json()["checked"] is True, r.text)
        check("full key never sent back", GOOD_KEY not in r.text)
        groq = next(k for k in r.json()["keys"] if k["id"] == "groq")
        check("masked hint shown", groq["set"] and groq["hint"] == keys.mask(GOOD_KEY), groq)
        text = ENV_PATH.read_text()
        check("written to the settings file", f"GROQ_API_KEY={GOOD_KEY}" in text)
        check("other settings kept", "# my settings" in text and "LLM_MODEL=custom-model" in text)
        check("applies without a restart", client.get("/api/settings").json()["groq_configured"])
        check("live settings updated", get_settings().groq_api_key == GOOD_KEY)

        r = client.put("/api/keys/groq", json={"value": GOOD_KEY[::-1]})
        check("saved key can't be overwritten", r.status_code == 409, r.text)

        r = client.put("/api/keys/elevenlabs", json={"value": ELEVEN_KEY})
        check("ElevenLabs key saved unchecked", r.status_code == 200 and r.json()["checked"] is None)
        check("only Groq keys are checked", checked_keys[-1] != ELEVEN_KEY)
        check("ElevenLabs enabled", client.get("/api/settings").json()["elevenlabs_configured"])

        r = client.request("DELETE", "/api/keys/groq", json={})
        check("delete needs the confirmation word", r.status_code == 400, r.text)
        r = client.request("DELETE", "/api/keys/groq", json={"confirm": "delete"})
        check("confirmation word is exact", r.status_code == 400)
        r = client.request("DELETE", "/api/keys/groq", json={"confirm": "DELETE"})
        check("delete works", r.status_code == 200 and not r.json()["keys"][0]["set"], r.text)
        check("deleted from the file", GOOD_KEY not in ENV_PATH.read_text())
        check("deleted live", not client.get("/api/settings").json()["groq_configured"])

        r = client.put("/api/keys/groq", json={"value": "gsk_offline_offline_offline_"})
        check("saved when Groq can't be reached", r.status_code == 200 and r.json()["checked"] is None)

    print("\nkeys: requests that must be refused")
    with local_client() as client:
        r = client.request("DELETE", "/api/keys/elevenlabs", json={"confirm": "DELETE"},
                           headers={"Origin": "http://evil.example"})
        check("other website refused", r.status_code == 403, r.text)
        r = client.request("DELETE", "/api/keys/elevenlabs", content='{"confirm":"DELETE"}',
                           headers={"Content-Type": "text/plain"})
        check("non-JSON body refused", r.status_code == 415, r.text)
        r = client.request("DELETE", "/api/keys/elevenlabs", json={"confirm": "DELETE"},
                           headers={"Origin": "http://localhost:8080"})
        check("same page allowed", r.status_code == 200, r.text)

        r = client.get("/api/keys", headers={"X-Forwarded-For": "203.0.113.9"})
        check("behind a proxy: read-only", r.json()["editable"] is False and r.json()["reason"])
        check("behind a proxy: no hints", all(k["hint"] is None for k in r.json()["keys"]))
        r = client.put("/api/keys/elevenlabs", json={"value": ELEVEN_KEY},
                       headers={"X-Forwarded-For": "203.0.113.9"})
        check("behind a proxy: refused", r.status_code == 403)
        r = client.put("/api/keys/elevenlabs", json={"value": ELEVEN_KEY},
                       headers={"Host": "192.168.1.5:8080"})
        check("LAN address refused", r.status_code == 403)
        r = client.put("/api/keys/elevenlabs", json={"value": ELEVEN_KEY},
                       headers={"Host": "attacker.example"})
        check("rebinding hostname refused", r.status_code == 403)

    with TestClient(app, base_url="http://localhost:8080", client=("192.168.1.20", 5000)) as client:
        check("from another device: read-only", client.get("/api/keys").json()["editable"] is False)
        check("from another device: no Quit", client.get("/api/settings").json()["can_quit"] is False)

    os.environ["ALLOW_KEY_EDITING"] = "false"
    get_settings.cache_clear()
    with local_client() as client:
        data = client.get("/api/keys").json()
        check("ALLOW_KEY_EDITING=false locks it", data["editable"] is False and "ALLOW_KEY_EDITING" in data["reason"])
        r = client.put("/api/keys/elevenlabs", json={"value": ELEVEN_KEY})
        check("ALLOW_KEY_EDITING=false refuses changes", r.status_code == 403)
    del os.environ["ALLOW_KEY_EDITING"]
    get_settings.cache_clear()

    original = keys.ENVIRONMENT_KEYS
    keys.ENVIRONMENT_KEYS = original | {"ELEVENLABS_API_KEY"}
    with local_client() as client:
        eleven = client.get("/api/keys").json()["keys"][1]
        check("environment key shown as locked", eleven["locked"] is True)
        r = client.put("/api/keys/elevenlabs", json={"value": ELEVEN_KEY})
        check("environment key can't be changed", r.status_code == 409 and "environment" in r.text)
    keys.ENVIRONMENT_KEYS = original


def test_quit() -> None:
    print("\nquit: desktop app only")
    stopped = threading.Event()
    with local_client() as client:
        r = client.post("/api/quit", json={})
        check("not offered without the launcher", r.status_code == 404)
        app.state.quit = stopped.set
        try:
            check("offered by the launcher", client.get("/api/settings").json()["can_quit"] is True)
            r = client.post("/api/quit", json={}, headers={"Origin": "http://evil.example"})
            check("other website can't quit it", r.status_code == 403)
            job = registry.create()
            r = client.post("/api/quit", json={})
            check("running job blocks a plain quit", r.status_code == 409, r.text)
            r = client.post("/api/quit", json={"force": True})
            check("force quits anyway", r.status_code == 200)
            job.finished_at = time.monotonic()
            check("server told to stop", stopped.wait(2))
        finally:
            del app.state.quit


def test_desktop() -> None:
    print("\ndesktop: folders and ports")
    saved = {k: os.environ.get(k) for k in ("XDG_CONFIG_HOME", "XDG_DATA_HOME")}
    os.environ["XDG_CONFIG_HOME"] = str(TMP / "xdg-config")
    os.environ["XDG_DATA_HOME"] = str(TMP / "xdg-data")
    if sys.platform.startswith("linux"):
        settings_file, data_dir = desktop.user_paths()
        check("settings in XDG config", settings_file == TMP / "xdg-config" / "remote-transcribe" / "settings.env")
        check("history in XDG data", data_dir == TMP / "xdg-data" / "remote-transcribe")
    for key, value in saved.items():
        if value is None:
            os.environ.pop(key, None)
        else:
            os.environ[key] = value

    env = TMP / "sets.env"
    env.write_text("# DATA_DIR=/nope\nDATA_DIR=\nOTHER=1\n")
    check("blank DATA_DIR doesn't count", not desktop._file_sets(env, "DATA_DIR"))
    env.write_text("DATA_DIR=/somewhere\n")
    check("DATA_DIR in settings is respected", desktop._file_sets(env, "DATA_DIR"))
    check("missing file is fine", not desktop._file_sets(TMP / "missing.env", "DATA_DIR"))

    # A port taken by something else is skipped.
    blocker = socket.socket()
    blocker.bind(("127.0.0.1", 0))
    blocker.listen()
    busy = blocker.getsockname()[1]
    try:
        port, running = desktop.choose_port(busy, "abc")
        check("skips a busy port", port != busy and not running, (busy, port))
    finally:
        blocker.close()
    check("different data folders, different instances",
          desktop.instance_id(TMP / "a") != desktop.instance_id(TMP / "b"))


def main() -> int:
    test_env_file_writing()
    test_endpoints()
    test_quit()
    test_desktop()
    print()
    if failures:
        print(f"{len(failures)} check(s) failed: {', '.join(failures)}")
        return 1
    print("All checks passed.")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    finally:
        import shutil

        shutil.rmtree(TMP, ignore_errors=True)
