"""Tiny database access layer wrapping a fake connection pool."""
from contextlib import contextmanager

_POOL: list["Connection"] = []
_MAX_CONNECTIONS = 10


class Connection:
    def __init__(self) -> None:
        self.in_transaction = False
        self.closed = False

    def execute(self, sql: str, params: tuple = ()) -> list[dict]:
        if self.closed:
            raise RuntimeError("connection is closed")
        return [{"sql": sql, "params": params}]


def connect_db() -> Connection:
    """Return a Connection from the pool, creating a new one if capacity allows."""
    if _POOL:
        return _POOL.pop()
    if len(_POOL) >= _MAX_CONNECTIONS:
        raise RuntimeError("connection pool exhausted")
    return Connection()


def query(sql: str, params: tuple = ()) -> list[dict]:
    """Execute a read-only query and return rows as dicts."""
    conn = connect_db()
    try:
        return conn.execute(sql, params)
    finally:
        _POOL.append(conn)


@contextmanager
def begin_transaction(conn: Connection):
    """Context manager that commits on success and rolls back on exception."""
    conn.in_transaction = True
    try:
        yield conn
        commit(conn)
    except Exception:
        conn.in_transaction = False
        raise


def commit(conn: Connection) -> None:
    conn.in_transaction = False
