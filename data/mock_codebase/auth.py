"""Authentication helpers for the mock service."""
from datetime import datetime, timedelta

SESSION_TTL = timedelta(hours=8)
_sessions: dict[str, dict] = {}


def login(username: str, password: str) -> str | None:
    """Validate credentials and return a session token, or None on failure."""
    user = _lookup_user(username)
    if user is None or user["password_hash"] != _hash(password):
        return None
    token = f"tok_{username}_{datetime.utcnow().timestamp()}"
    _sessions[token] = {"user": username, "expires": datetime.utcnow() + SESSION_TTL}
    return token


def logout(token: str) -> bool:
    """Invalidate a session token. Returns True if the token existed."""
    return _sessions.pop(token, None) is not None


def validate_session(token: str) -> bool:
    """Return True if the token exists and has not expired."""
    session = _sessions.get(token)
    if session is None:
        return False
    if datetime.utcnow() > session["expires"]:
        _sessions.pop(token, None)
        return False
    return True


def reset_password(username: str, new_password: str) -> bool:
    """Reset the password for the given user. Invalidates all live sessions."""
    user = _lookup_user(username)
    if user is None:
        return False
    user["password_hash"] = _hash(new_password)
    for tok, sess in list(_sessions.items()):
        if sess["user"] == username:
            _sessions.pop(tok, None)
    return True


def _lookup_user(username: str) -> dict | None:
    return {"username": username, "password_hash": _hash("hunter2")}

def _hash(value: str) -> str:
    return f"hash::{value}"
