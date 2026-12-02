"""Optional second listener so a phone on the same network can use the app.

Browsers only allow the microphone on localhost or over HTTPS, so a phone
reaching the PC by its LAN address needs HTTPS. This serves the same app over
HTTPS with a self-signed certificate on PHONE_PORT, next to the normal
listener, which is left exactly as it was (http://localhost:8080).

It runs inside the main server's lifespan, so it works with any start
command (uvicorn by hand, the FastTrans launcher) once PHONE_ACCESS is on.
"""

from __future__ import annotations

import asyncio
import contextlib
import ipaddress
import shutil
import socket
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import uvicorn

from .config import Settings

TAILSCALE_NET = ipaddress.ip_network("100.64.0.0/10")
TAILSCALE_PROBE = "100.100.100.100"  # Tailscale's resolver; routed via tailscale0 when it's up
INTERNET_PROBE = "8.8.8.8"
SHUTDOWN_SECONDS = 5


class _SecondaryServer(uvicorn.Server):
    """A uvicorn server that leaves signals to the main one, which stops it."""

    @contextlib.contextmanager
    def capture_signals(self) -> Iterator[None]:
        yield

    def install_signal_handlers(self) -> None:  # uvicorn < 0.29
        pass


def _route_source(target: str) -> str | None:
    """The local address the OS would use to reach target. Sends nothing."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.connect((target, 9))
            address = probe.getsockname()[0]
    except OSError:
        return None
    return None if ipaddress.ip_address(address).is_loopback else address


def phone_addresses() -> list[tuple[str, str]]:
    """(label, ip) pairs a phone could use: the LAN address, plus Tailscale if it's up."""
    found: list[tuple[str, str]] = []
    lan = _route_source(INTERNET_PROBE)
    if lan is None:  # offline: fall back to whatever the hostname resolves to
        with contextlib.suppress(OSError):
            candidate = socket.gethostbyname(socket.gethostname())
            if not ipaddress.ip_address(candidate).is_loopback:
                lan = candidate
    if lan and ipaddress.ip_address(lan) not in TAILSCALE_NET:
        found.append(("Same Wi-Fi", lan))

    tailscale = _route_source(TAILSCALE_PROBE)
    if tailscale and ipaddress.ip_address(tailscale) in TAILSCALE_NET:
        found.append(("Tailscale", tailscale))
    return found


def ensure_certificate(tls_dir: Path, ips: list[str]) -> tuple[Path, Path] | None:
    """Self-signed certificate for the phone listener, made once with openssl."""
    cert, key = tls_dir / "cert.pem", tls_dir / "key.pem"
    if cert.is_file() and key.is_file():
        return cert, key

    openssl = shutil.which("openssl")
    if openssl is None:
        print("  openssl is not installed, so phone access falls back to plain HTTP.")
        return None

    tls_dir.mkdir(parents=True, exist_ok=True)
    san = ",".join(["DNS:localhost", "IP:127.0.0.1", *(f"IP:{ip}" for ip in ips)])
    try:
        subprocess.run(
            [
                openssl, "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-sha256",
                "-days", "825", "-keyout", str(key), "-out", str(cert),
                "-subj", "/CN=Remote Transcribe (this PC)",
                "-addext", f"subjectAltName={san}",
            ],
            check=True, capture_output=True, text=True, timeout=60,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        detail = getattr(exc, "stderr", "") or exc
        print(f"  Could not create a certificate ({str(detail).strip()}), "
              "so phone access falls back to plain HTTP.")
        cert.unlink(missing_ok=True)
        key.unlink(missing_ok=True)
        return None
    key.chmod(0o600)
    return cert, key


def _terminal_qr(url: str) -> str | None:
    qrencode = shutil.which("qrencode")
    if qrencode is None or not sys.stdout.isatty():
        return None
    try:
        result = subprocess.run(
            [qrencode, "-t", "ANSIUTF8", "-m", "2", url],
            check=True, capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout


def qr_svg(url: str) -> str | None:
    qrencode = shutil.which("qrencode")
    if qrencode is None:
        return None
    try:
        result = subprocess.run(
            [qrencode, "-t", "SVG", "-m", "2", "-o", "-", url],
            check=True, capture_output=True, text=True, timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout


class PhoneAccess:
    def __init__(self) -> None:
        self.urls: list[dict[str, str]] = []
        self.secure = False
        self._server: _SecondaryServer | None = None
        self._task: asyncio.Task[None] | None = None

    async def start(self, app: Any, settings: Settings) -> None:
        if not settings.phone_access:
            return

        port = settings.phone_port
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            sock.bind(("0.0.0.0", port))
        except OSError as exc:
            sock.close()
            print(f"  Phone access is off: port {port} is not available ({exc.strerror}).\n"
                  "  Set PHONE_PORT in .env to a free port.\n")
            return

        addresses = phone_addresses()
        tls = ensure_certificate(settings.data_dir / "tls", [ip for _, ip in addresses])
        self.secure = tls is not None
        config = uvicorn.Config(
            app,
            lifespan="off",       # the main server already ran startup
            log_config=None,      # keep the main server's logging setup
            timeout_graceful_shutdown=SHUTDOWN_SECONDS,
            ssl_certfile=str(tls[0]) if tls else None,
            ssl_keyfile=str(tls[1]) if tls else None,
        )
        try:
            config.load()
        except Exception as exc:  # noqa: BLE001 - a bad cert must not take the app down
            sock.close()
            print(f"  Phone access is off: {exc}\n")
            return

        self._server = _SecondaryServer(config)
        self._task = asyncio.create_task(self._server.serve(sockets=[sock]))
        self._task.add_done_callback(self._report_crash)

        scheme = "https" if self.secure else "http"
        self.urls = [{"label": label, "url": f"{scheme}://{ip}:{port}"} for label, ip in addresses]
        self._print_banner(port, settings.auth_enabled)

    def _print_banner(self, port: int, auth_enabled: bool) -> None:
        if not self.urls:
            print(f"  Phone access is on (port {port}), but this PC has no network address "
                  "right now. Connect to Wi-Fi and restart.\n")
            return
        width = max(len(entry["url"]) for entry in self.urls)
        lines = ["", "  On your phone, open:"]
        lines += [f"      {entry['url']:<{width}}   ({entry['label']})" for entry in self.urls]
        if self.secure:
            lines += [
                "  The first time, the phone warns that the connection isn't private. That's",
                "  this app's own certificate. Tap Advanced > Proceed (Android) or",
                "  Show Details > visit this website (iPhone).",
            ]
        else:
            lines += ["  Without HTTPS the phone can upload files but can't use its microphone."]
        if not auth_enabled:
            lines += [
                "  No APP_PASSWORD is set, so anyone on this network (or your Tailscale) can",
                "  use the app, read your transcripts and spend your Groq credits.",
            ]
        print("\n".join(lines))
        qr = _terminal_qr(self.urls[0]["url"])
        if qr:
            print(qr, end="")
        print()

    def _report_crash(self, task: asyncio.Task[None]) -> None:
        if task.cancelled() or task.exception() is None:
            return
        print(f"  Phone access stopped unexpectedly: {task.exception()!r}")

    async def stop(self) -> None:
        if self._server is None or self._task is None:
            return
        self._server.should_exit = True
        try:
            await asyncio.wait_for(asyncio.shield(self._task), SHUTDOWN_SECONDS + 2)
        except (asyncio.TimeoutError, Exception):  # noqa: BLE001 - shutting down regardless
            self._server.force_exit = True
            self._task.cancel()
            with contextlib.suppress(asyncio.CancelledError, Exception):
                await self._task
        self._server = None
        self._task = None
