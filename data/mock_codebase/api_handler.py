"""HTTP API entry points and middleware."""
from . import auth


ROUTES: dict[str, callable] = {}


def route(path: str):
    """Decorator that registers a handler for the given path."""
    def wrap(fn):
        ROUTES[path] = fn
        return fn
    return wrap


def handle_request(method: str, path: str, headers: dict, body: dict) -> dict:
    """Dispatch an inbound request to the registered handler."""
    handler = ROUTES.get(path)
    if handler is None:
        return {"status": 404, "body": {"error": "not found"}}
    if not auth_middleware(headers):
        return {"status": 401, "body": {"error": "unauthorized"}}
    try:
        return handler(method, headers, body)
    except Exception as exc:
        return {"status": 500, "body": {"error": str(exc)}}


def auth_middleware(headers: dict) -> bool:
    """Reject requests that lack a valid session token."""
    token = headers.get("Authorization", "").removeprefix("Bearer ").strip()
    if not token:
        return False
    return auth.validate_session(token)


@route("/health")
def health(method: str, headers: dict, body: dict) -> dict:
    return {"status": 200, "body": {"ok": True}}


@route("/login")
def login_endpoint(method: str, headers: dict, body: dict) -> dict:
    token = auth.login(body.get("username", ""), body.get("password", ""))
    if token is None:
        return {"status": 401, "body": {"error": "invalid credentials"}}
    return {"status": 200, "body": {"token": token}}
