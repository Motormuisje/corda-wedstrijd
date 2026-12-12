"""Coere Forge memory (server side only, stdlib only). Optional, and switched off unless asked for.

Coere is a cloud service: anything sent here leaves the laptop. This app works fully without it, on
a profile worked out from the person's own measurements (tools/energy_curve.py, local_profile), so
Coere can only ever add to what is already there. Two rules follow, and the code enforces them:

  1. **Nothing goes out unless Coere is switched on**, with COERE_ENABLED=1 or enable(). Off, every
     call below returns empty and no request is made. Off is the default.
  2. **Nothing is sent that cannot be shown first.** outbox() returns exactly what would leave, and
     server.py prints it, so there is no sending that nobody saw.

One Coere end user per person, e.g. user_id = "user_001".
- add_event(...)     one observation, in the background
- get_context(...)   what Coere knows, as text
- delete_resident()  remove a person from Coere entirely

Coere must never break the pipeline: every error is swallowed and logged as a warning.
"""
from __future__ import annotations

import json
import logging
import os
import threading
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from urllib.parse import quote

BASE = "https://www.coere.ai/api/dev/v1"
log = logging.getLogger("coere")


def _load_env() -> None:
    """Read COERE_API_KEY from .env next to this file if it is not already set."""
    if os.environ.get("COERE_API_KEY"):
        return
    env = Path(__file__).with_name(".env")
    if env.exists():
        for line in env.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip())


_load_env()

# Off unless asked for. COERE_ENABLED=1 in the environment or .env, or enable() from code.
ENABLED = os.environ.get("COERE_ENABLED", "").strip().lower() in ("1", "true", "yes", "on")
_OUTBOX: list[dict] = []        # everything that has left this laptop, for showing the person


def enable(on: bool = True) -> bool:
    """Switch Coere on or off. Returns whether it is now on; it cannot go on without a key."""
    global ENABLED
    ENABLED = bool(on) and bool(os.environ.get("COERE_API_KEY", "").strip())
    return ENABLED


def available() -> bool:
    return bool(os.environ.get("COERE_API_KEY", "").strip())


def status() -> str:
    if not available():
        return "off (no key)"
    return "on" if ENABLED else "off"


def outbox() -> list[dict]:
    """Everything that has been sent to Coere in this run, newest last."""
    return list(_OUTBOX)


class CoereHTTPError(Exception):
    def __init__(self, status: int, body: dict, headers):
        self.status = status
        self.body = body
        self.headers = headers
        super().__init__(f"{status} {body.get('code')} request_id={body.get('request_id')}")


def _request(method: str, path: str, body: dict | None = None, timeout: float = 5,
             extra_headers: dict | None = None) -> dict:
    # The one choke point. Switched off, nothing leaves the laptop and every caller sees an empty
    # answer, which they all already treat as "Coere knows nothing".
    if not ENABLED:
        return {}
    if not available():
        log.warning("coere: no COERE_API_KEY, nothing sent")
        return {}
    if body is not None:
        _OUTBOX.append({"at": time.strftime("%H:%M:%S"), "method": method, "path": path, "sent": body})
    headers = {"Authorization": f"Bearer {os.environ.get('COERE_API_KEY', '')}",
               "Content-Type": "application/json", **(extra_headers or {})}
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(BASE + path, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            payload = json.loads(e.read() or b"{}")
        except ValueError:
            payload = {}
        if payload.get("code") == "out_of_credits":
            log.warning("Coere: out of credits, top up at coere.ai/developer")
        raise CoereHTTPError(e.code, payload, e.headers) from None


def get_context(resident_id: str, query: str = "", max_chars: int = 4000) -> str:
    """What Coere knows about this resident. '' on any error or for a new resident. Never retried."""
    try:
        body = {"user_id": resident_id, "max_chars": max_chars}
        if query:
            body["query"] = query
        return _request("POST", "/context", body, timeout=5).get("context", "") or ""
    except Exception as e:  # noqa: BLE001 - memory is optional
        log.warning("coere context failed: %s", e)
        return ""


def _add_blocking(resident_id: str, payload: dict, wait: bool = False) -> dict | None:
    key = str(uuid.uuid4())  # one Idempotency-Key for all retries of this add
    path = "/memories?wait=true" if wait else "/memories"
    for attempt in range(3):
        retry_after = None
        try:
            return _request("POST", path, {"user_id": resident_id, **payload},
                            timeout=30 if wait else 10, extra_headers={"Idempotency-Key": key})
        except CoereHTTPError as e:
            if e.status not in (429, 500, 503):
                log.warning("coere add failed: %s", e)
                return None
            retry_after = e.headers.get("Retry-After") if e.headers else None
        except Exception as e:  # noqa: BLE001 - network error, retry
            log.warning("coere add network error: %s", e)
        time.sleep(float(retry_after) if retry_after and retry_after.isdigit() else 0.5 * 2 ** attempt)
    return None


def add_memory(resident_id: str, messages: list[dict]) -> None:
    """Background add of [{'role': 'user'|'assistant', 'content': ...}]. Returns immediately."""
    threading.Thread(target=_add_blocking, args=(resident_id, {"messages": messages}), daemon=True).start()


def add_event(resident_id: str, text: str, metadata: dict | None = None) -> None:
    """Background add of one observation, e.g. 'Val gedetecteerd in badkamer om 14:12'. Returns immediately."""
    payload: dict = {"text": text}
    if metadata:
        payload["metadata"] = metadata
    threading.Thread(target=_add_blocking, args=(resident_id, payload), daemon=True).start()


def search(resident_id: str, query: str, limit: int = 10) -> list[dict]:
    try:
        return _request("POST", "/memories/search",
                        {"user_id": resident_id, "query": query, "limit": limit}, timeout=5).get("results", [])
    except Exception as e:  # noqa: BLE001
        log.warning("coere search failed: %s", e)
        return []


def delete_resident(resident_id: str) -> None:
    try:
        _request("DELETE", f"/users/{quote(resident_id, safe='')}", timeout=10)
    except Exception as e:  # noqa: BLE001
        log.warning("coere delete failed: %s", e)


def alert_prompt(resident_id: str, event_text: str) -> str:
    """System prompt for the LLM that writes the alert, with the resident's memory appended as-is."""
    base = ("Je schrijft een kort alarmbericht (max 2 zinnen, Nederlands) voor een mantelzorger "
            "over een gebeurtenis die een WiFi-sensor detecteerde. Zeg of dit afwijkt van het normale "
            "patroon van deze bewoner.")
    ctx = get_context(resident_id, event_text)
    return f"{base}\n\n{ctx}" if ctx else base
