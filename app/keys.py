"""API keys entered in the app itself, for people running it on their own PC.

On a server the keys belong in .env (or the environment) and stay there:
changing them from a browser is only allowed when the request comes straight
from this computer (no proxy in between) to a localhost address, and can be
switched off entirely with ALLOW_KEY_EDITING=false. The keys themselves never
go back to the browser, only a masked hint.
"""

from __future__ import annotations

import ipaddress
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

import httpx
from fastapi import HTTPException, Request, status

from .config import ENVIRONMENT_KEYS, Settings, env_file, get_settings, parse_env_line
from .engines.groq import BASE_URL as GROQ_BASE_URL

LOCAL_HOSTNAMES = {"localhost", "127.0.0.1", "::1"}
PROXY_HEADERS = ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-real-ip")
CHECK_TIMEOUT_SECONDS = 10.0


@dataclass(frozen=True)
class KeySpec:
    id: str
    env: str
    attr: str  # field on Settings
    label: str
    required: bool
    url: str
    purpose: str


KEYS = {
    spec.id: spec
    for spec in (
        KeySpec(
            id="groq",
            env="GROQ_API_KEY",
            attr="groq_api_key",
            label="Groq API key",
            required=True,
            url="https://console.groq.com/keys",
            purpose="Needed for every transcription. Free to create.",
        ),
        KeySpec(
            id="elevenlabs",
            env="ELEVENLABS_API_KEY",
            attr="elevenlabs_api_key",
            label="ElevenLabs API key",
            required=False,
            url="https://elevenlabs.io/app/settings/api-keys",
            purpose="Optional. Adds the Scribe model and real speaker separation.",
        ),
    )
}


# --------------------------------------------------------------------------- access

def _hostname(host_header: str) -> str:
    host = host_header.strip().lower()
    if host.startswith("["):  # [::1]:8080
        return host[1:].partition("]")[0]
    if host.count(":") == 1:
        return host.partition(":")[0]
    return host


def editing_blocked(request: Request, settings: Settings) -> str | None:
    """Why keys can't be changed from this request, or None if they can."""
    if not settings.allow_key_editing:
        return "Key editing is switched off on this server (ALLOW_KEY_EDITING=false)."
    if any(request.headers.get(name) for name in PROXY_HEADERS):
        return "This page is reached through a proxy, so the keys are managed in the server's .env file."
    peer = request.client.host if request.client else ""
    try:
        local_peer = ipaddress.ip_address(peer).is_loopback
    except ValueError:
        local_peer = False
    if not local_peer or _hostname(request.headers.get("host", "")) not in LOCAL_HOSTNAMES:
        return "API keys can only be changed on the computer running the app, at http://localhost."
    return None


def require_local_change(request: Request, settings: Settings) -> None:
    """Gate for anything that changes this computer's setup from the browser.

    Besides the locality check, a browser request has to come from this same
    page: other websites can't send JSON here without a CORS preflight, and
    the Origin check stops them even if they try.
    """
    reason = editing_blocked(request, settings)
    if reason:
        raise HTTPException(status.HTTP_403_FORBIDDEN, reason)
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/") != f"{request.url.scheme}://{request.headers.get('host', '')}":
        raise HTTPException(status.HTTP_403_FORBIDDEN, "That request came from another site.")
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/json":
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Send JSON.")


# --------------------------------------------------------------------------- reading

def mask(value: str) -> str:
    if len(value) < 12:
        return "•" * 8
    return f"{value[:4]}…{value[-4:]}"


def current_value(settings: Settings, spec: KeySpec) -> str:
    return str(getattr(settings, spec.attr))


def from_environment(spec: KeySpec) -> bool:
    """Set outside the .env file, which the app can't (and shouldn't) change."""
    return spec.env in ENVIRONMENT_KEYS


def describe(settings: Settings, request: Request) -> dict:
    blocked = editing_blocked(request, settings)
    keys = []
    for spec in KEYS.values():
        value = current_value(settings, spec)
        keys.append({
            "id": spec.id,
            "label": spec.label,
            "env": spec.env,
            "required": spec.required,
            "url": spec.url,
            "purpose": spec.purpose,
            "set": bool(value),
            "hint": mask(value) if value and not blocked else None,
            "locked": from_environment(spec),
        })
    return {"editable": blocked is None, "reason": blocked, "keys": keys,
            "file": str(env_file()) if not blocked else None}


# --------------------------------------------------------------------------- writing

def clean_value(raw: object) -> str:
    value = str(raw or "").strip()
    if not value:
        raise ValueError("Paste a key first.")
    if len(value) > 400 or not value.isascii() or not value.isprintable() or any(
        c in value for c in " \t\"'#\\"
    ):
        raise ValueError("That doesn't look like an API key. Copy it again, without spaces or quotes.")
    if len(value) < 16:
        raise ValueError("That key is too short. Copy the whole key.")
    return value


def write_env_value(path: Path, name: str, value: str) -> None:
    """Set NAME=value in the .env file, keeping every other line as it was."""
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else [
        "# Remote Transcribe settings. API keys are added here by the app.",
    ]
    replaced = False
    for index, raw in enumerate(lines):
        parsed = parse_env_line(raw)
        if parsed and parsed[0] == name:
            if replaced:
                lines[index] = ""  # a duplicate would win on the next read
            else:
                lines[index] = f"{name}={value}"
                replaced = True
    if not replaced:
        lines.append(f"{name}={value}")

    path.parent.mkdir(parents=True, exist_ok=True)
    handle = tempfile.NamedTemporaryFile(
        "w", encoding="utf-8", dir=path.parent, prefix=".env-", delete=False
    )
    try:
        with handle:
            handle.write("\n".join(lines) + "\n")
        os.chmod(handle.name, 0o600)
        os.replace(handle.name, path)
    except BaseException:
        Path(handle.name).unlink(missing_ok=True)
        raise


def store(spec: KeySpec, value: str) -> None:
    """Save to the .env file and apply it without a restart."""
    write_env_value(env_file(), spec.env, value)
    os.environ[spec.env] = value
    get_settings.cache_clear()


async def check_groq_key(value: str) -> bool | None:
    """Ask Groq whether it accepts the key: True, False, or None if Groq
    couldn't be reached (then the key is saved unchecked)."""
    try:
        async with httpx.AsyncClient(timeout=CHECK_TIMEOUT_SECONDS) as client:
            response = await client.get(
                f"{GROQ_BASE_URL}/models", headers={"Authorization": f"Bearer {value}"}
            )
    except httpx.HTTPError:
        return None
    if response.status_code in (401, 403):
        return False
    return True if response.is_success else None
