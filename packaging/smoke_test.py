"""Start a built desktop app and check it really works.

    python packaging/smoke_test.py build/dist/RemoteTranscribe/RemoteTranscribe[.exe]
    python packaging/smoke_test.py build/dist/RemoteTranscribe-*.AppImage

Runs it with throwaway settings and history folders, then: the page and
the key API answer, an uploaded recording gets through the bundled ffmpeg
(it stops at Groq, which rejects the fake key), and Quit stops the app.
Needs an internet connection for that Groq answer.
"""

from __future__ import annotations

import io
import json
import math
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
import wave
from pathlib import Path

PORT = 8090
BASE = f"http://localhost:{PORT}"
FAKE_KEY = "gsk_smoketest_not_a_real_key_000000000000"


def request(path: str, data: bytes | None = None, headers: dict | None = None,
            method: str | None = None) -> dict:
    req = urllib.request.Request(BASE + path, data=data, headers=headers or {}, method=method)
    with urllib.request.urlopen(req, timeout=10) as response:
        return json.load(response)


def tone_wav(seconds: float = 2.0, rate: int = 16000) -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(b"".join(
            struct.pack("<h", int(12000 * math.sin(2 * math.pi * 440 * i / rate)))
            for i in range(int(seconds * rate))
        ))
    return buffer.getvalue()


def multipart(fields: dict[str, str], name: str, filename: str, content: bytes) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, v in fields.items()
    ]
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"; filename="{filename}"\r\n'
        "Content-Type: audio/wav\r\n\r\n".encode() + content + b"\r\n"
    )
    parts.append(f"--{boundary}--\r\n".encode())
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def main() -> int:
    app = Path(sys.argv[1]).resolve()
    home = Path(tempfile.mkdtemp(prefix="rt-smoke-"))
    env = dict(os.environ, APPIMAGE_EXTRACT_AND_RUN="1")
    for name in ("GROQ_API_KEY", "ELEVENLABS_API_KEY", "APP_PASSWORD", "DATA_DIR", "ENV_FILE"):
        env.pop(name, None)
    if sys.platform == "win32":
        env["LOCALAPPDATA"] = str(home)
        settings = home / "RemoteTranscribe" / "settings.env"
        log = home / "RemoteTranscribe" / "data" / "app.log"
    else:
        env["XDG_CONFIG_HOME"] = str(home / "config")
        env["XDG_DATA_HOME"] = str(home / "data")
        settings = home / "config" / "remote-transcribe" / "settings.env"
        log = home / "data" / "remote-transcribe" / "app.log"
    settings.parent.mkdir(parents=True)
    settings.write_text(f"GROQ_API_KEY={FAKE_KEY}\n", encoding="utf-8")

    process = subprocess.Popen([str(app), "--port", str(PORT), "--no-browser"], env=env)
    failures: list[str] = []

    def check(label: str, ok: bool, detail: object = "") -> None:
        print(f"{'PASS' if ok else 'FAIL'}  {label}" + ("" if ok else f"  {detail}"), flush=True)
        if not ok:
            failures.append(label)

    try:
        health = None
        for _ in range(120):
            try:
                health = request("/healthz")
                break
            except (OSError, ValueError):
                if process.poll() is not None:
                    break
                time.sleep(0.5)
        check("app starts and answers", bool(health and health.get("app") == "remote-transcribe"), health)
        if not health:
            return 1

        with urllib.request.urlopen(BASE + "/", timeout=10) as response:
            check("serves the page", b"Remote Transcribe" in response.read())
        keys = request("/api/keys")
        check("keys can be managed in the app", keys["editable"] is True, keys)
        check("reads settings.env", keys["keys"][0]["set"] is True, keys)
        check("never returns the key", FAKE_KEY not in json.dumps(keys))
        check("Quit is offered", request("/api/settings")["can_quit"] is True)

        body, content_type = multipart({"cleanup": "raw"}, "file", "tone.wav", tone_wav())
        job_id = request("/api/transcribe", body, {"Content-Type": content_type})["job_id"]
        job: dict = {}
        for _ in range(120):
            job = request(f"/api/jobs/{job_id}")
            if job.get("done"):
                break
            time.sleep(0.5)
        check("audio goes through the bundled ffmpeg to Groq",
              job.get("done") and "rejected the API key" in (job.get("error") or ""), job)

        request("/api/quit", b"{}", {"Content-Type": "application/json"}, "POST")
        try:
            process.wait(timeout=15)
            check("Quit stops the app", True)
        except subprocess.TimeoutExpired:
            check("Quit stops the app", False)
    finally:
        if process.poll() is None:
            process.kill()
        if failures and log.is_file():
            print("\n--- app.log ---\n" + log.read_text(encoding="utf-8", errors="replace"))
        shutil.rmtree(home, ignore_errors=True)

    print("\nall passed" if not failures else f"\n{len(failures)} failed")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
