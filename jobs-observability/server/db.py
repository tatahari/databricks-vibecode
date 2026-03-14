"""Databricks SQL query executor using the SQL connector."""

import hashlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor

from databricks.sql import connect
from databricks.sql.client import Connection
from typing import Optional
from datetime import date, datetime
from decimal import Decimal
from .config import get_workspace_host, get_token, get_warehouse_id

_connection: Optional[Connection] = None
_conn_lock = threading.Lock()

# TTL cache: { hash -> (timestamp, result) }
_cache: dict[str, tuple[float, list[dict]]] = {}
_cache_lock = threading.Lock()
_CACHE_TTL = 120  # seconds

# Shared thread pool for parallel queries
executor = ThreadPoolExecutor(max_workers=4)


def get_connection() -> Connection:
    global _connection
    with _conn_lock:
        if _connection is None or not _connection.open:
            host = get_workspace_host().replace("https://", "")
            token = get_token()
            warehouse_id = get_warehouse_id()
            _connection = connect(
                server_hostname=host,
                http_path=f"/sql/1.0/warehouses/{warehouse_id}",
                access_token=token,
            )
    return _connection


def _serialize_value(val):
    """Convert non-JSON-serializable types."""
    if val is None:
        return None
    if isinstance(val, Decimal):
        return float(val)
    if isinstance(val, datetime):
        return val.isoformat()
    if isinstance(val, date):
        return val.isoformat()
    return val


def _cache_key(sql: str) -> str:
    return hashlib.md5(sql.encode()).hexdigest()


def execute_query(sql: str) -> list[dict]:
    """Execute a SQL query and return results as list of dicts (cached)."""
    key = _cache_key(sql)

    with _cache_lock:
        if key in _cache:
            ts, result = _cache[key]
            if time.time() - ts < _CACHE_TTL:
                return result
            del _cache[key]

    conn = get_connection()
    cursor = conn.cursor()
    try:
        cursor.execute(sql)
        columns = [desc[0] for desc in cursor.description] if cursor.description else []
        rows = cursor.fetchall()
        result = [
            {col: _serialize_value(val) for col, val in zip(columns, row)}
            for row in rows
        ]
    finally:
        cursor.close()

    with _cache_lock:
        _cache[key] = (time.time(), result)

    return result


def invalidate_cache():
    """Clear all cached query results."""
    with _cache_lock:
        _cache.clear()


def close_connection():
    global _connection
    if _connection and _connection.open:
        _connection.close()
        _connection = None
