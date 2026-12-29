"""Manager login: one shared passcode plus a typed name, kept in a signed cookie.

The name is NOT verified. It says who the person claims to be.
"""

import base64
import hashlib
import hmac
import json
import time

from fastapi import HTTPException, Request

COOKIE = "scout_session"
SESSION_SECONDS = 12 * 60 * 60
MAX_FAILURES = 10  # wrong passcodes allowed per address in each window
WINDOW_SECONDS = 60


def _signature(payload, secret):
    return hmac.new(secret.encode(), payload.encode(), hashlib.sha256).hexdigest()


def make_session(name, secret):
    data = {"name": name, "until": int(time.time()) + SESSION_SECONDS}
    payload = base64.urlsafe_b64encode(json.dumps(data).encode()).decode()
    return f"{payload}.{_signature(payload, secret)}"


def read_session(cookie, secret):
    """The manager's name, or None if the cookie is missing, changed or out of date."""
    payload, _, signature = (cookie or "").partition(".")
    if not secret or not hmac.compare_digest(signature.encode(), _signature(payload, secret).encode()):
        return None
    data = json.loads(base64.urlsafe_b64decode(payload))
    return data["name"] if data["until"] > time.time() else None


def require_manager(request: Request):
    """Put on every manager endpoint. Returns the name to write in the record."""
    name = read_session(request.cookies.get(COOKIE), request.app.state.session_secret)
    if name is None:
        raise HTTPException(401, "Please log in")
    return name


def client_address(request: Request):
    # Caddy adds the address it saw as the last entry. Earlier entries could be made up by the caller.
    forwarded = request.headers.get("x-forwarded-for", "")
    return forwarded.split(",")[-1].strip() or (request.client.host if request.client else "unknown")


class FailureLimit:
    """Slows down passcode guessing. Kept in memory: there is one app process."""

    def __init__(self):
        self.failures = {}

    def blocked(self, address):
        recent = [at for at in self.failures.get(address, []) if at > time.time() - WINDOW_SECONDS]
        self.failures[address] = recent
        return len(recent) >= MAX_FAILURES

    def add(self, address):
        self.failures.setdefault(address, []).append(time.time())
