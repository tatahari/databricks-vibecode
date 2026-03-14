"""
Databricks SQL connection helper for the Savera App backend.

Strategy: Maintain a small pool of reusable connections (default 4) to avoid
cold-start overhead per query. Query results are cached for 5 minutes so the
UI feels instant after first load.
"""

import os
import logging
import queue
import threading
import time
from contextlib import contextmanager
from typing import Any

from databricks.sdk import WorkspaceClient
from databricks import sql as databricks_sql

logger = logging.getLogger(__name__)

WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "d70afe7625a1508e")
CATALOG = os.environ.get("CATALOG", "sree_lakebase_catalog")

# ---------------------------------------------------------------------------
# Singleton WorkspaceClient
# ---------------------------------------------------------------------------
_wc_lock = threading.Lock()
_workspace_client: WorkspaceClient | None = None


def get_workspace_client() -> WorkspaceClient:
    global _workspace_client
    if _workspace_client is None:
        with _wc_lock:
            if _workspace_client is None:
                _workspace_client = WorkspaceClient()
                logger.info("WorkspaceClient initialised (host=%s)", _workspace_client.config.host)
    return _workspace_client


# ---------------------------------------------------------------------------
# Connection factory
# ---------------------------------------------------------------------------
def _get_token() -> str:
    """Extract a bearer token from the WorkspaceClient's auth provider.
    Works with PAT, M2M OAuth (Databricks Apps), and any other auth method."""
    w = get_workspace_client()
    # w.config.token is only set for PAT auth; for OAuth / Apps it is None.
    if w.config.token:
        return w.config.token
    # Fall back to the SDK's credential provider which handles M2M OAuth.
    # SDK 0.38: authenticate() returns a dict of headers (no args).
    headers = w.config.authenticate()
    auth_header = headers.get("Authorization", "")
    return auth_header.removeprefix("Bearer ").strip()


def _create_connection():
    w = get_workspace_client()
    host = w.config.host
    if host.startswith("https://"):
        host = host[len("https://"):]
    elif host.startswith("http://"):
        host = host[len("http://"):]

    return databricks_sql.connect(
        server_hostname=host,
        http_path=f"/sql/1.0/warehouses/{WAREHOUSE_ID}",
        access_token=_get_token(),
        catalog=CATALOG,
    )


# ---------------------------------------------------------------------------
# Connection Pool
# ---------------------------------------------------------------------------
POOL_SIZE = int(os.environ.get("DB_POOL_SIZE", "4"))
_pool: queue.Queue | None = None
_pool_init_lock = threading.Lock()


def _init_pool():
    """Initialise the connection pool with POOL_SIZE connections."""
    global _pool
    if _pool is not None:
        return
    with _pool_init_lock:
        if _pool is not None:
            return
        _pool = queue.Queue(maxsize=POOL_SIZE)
        for i in range(POOL_SIZE):
            try:
                conn = _create_connection()
                _pool.put(conn)
                logger.info("Pool connection %d/%d created", i + 1, POOL_SIZE)
            except Exception:
                logger.exception("Failed to create pool connection %d", i + 1)
        logger.info("Connection pool initialized (%d connections)", _pool.qsize())


@contextmanager
def _pooled_connection():
    """Borrow a connection from the pool, return it when done.
    If the connection is broken, replace it with a fresh one."""
    _init_pool()
    conn = _pool.get(timeout=30)
    try:
        yield conn
        _pool.put(conn)
    except Exception:
        # Connection is likely broken; close it and create a fresh one
        try:
            conn.close()
        except Exception:
            pass
        try:
            fresh = _create_connection()
            _pool.put(fresh)
        except Exception:
            logger.exception("Failed to replace broken pool connection")
        raise


# ---------------------------------------------------------------------------
# TTL Cache
# ---------------------------------------------------------------------------
_cache: dict[str, tuple[float, list[dict]]] = {}
_cache_lock = threading.Lock()
CACHE_TTL_SECONDS = 300  # 5 minutes


def _cache_get(key: str) -> list[dict] | None:
    with _cache_lock:
        entry = _cache.get(key)
        if entry and time.time() - entry[0] < CACHE_TTL_SECONDS:
            return entry[1]
        _cache.pop(key, None)
    return None


def _cache_set(key: str, data: list[dict]):
    with _cache_lock:
        _cache[key] = (time.time(), data)


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------
def execute_query(query: str, params: dict[str, Any] | None = None, use_cache: bool = True) -> list[dict]:
    """
    Execute a SQL query and return results as a list of dicts.
    Uses a pooled connection (thread-safe).
    Results are cached for 5 minutes.
    """
    cache_key = query.strip()
    if use_cache:
        cached = _cache_get(cache_key)
        if cached is not None:
            return cached

    try:
        with _pooled_connection() as conn:
            with conn.cursor() as cursor:
                cursor.execute(query, parameters=params)
                columns = [desc[0] for desc in cursor.description] if cursor.description else []
                rows = cursor.fetchall()
                result = [dict(zip(columns, row)) for row in rows]
                if use_cache:
                    _cache_set(cache_key, result)
                return result
    except Exception:
        logger.exception("SQL query failed: %s", query[:200])
        return []
