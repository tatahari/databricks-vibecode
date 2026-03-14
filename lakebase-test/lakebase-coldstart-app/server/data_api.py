"""
Lakebase data access helper.
Uses asyncpg for direct PostgreSQL connections via the Lakebase endpoint.
Also provides endpoint status checking via the Databricks API.

Authentication flow:
- Generates a database credential via POST /api/2.0/postgres/credentials
- Extracts the 'sub' claim from the credential JWT to use as the DB user
- Connects to the Lakebase endpoint using asyncpg with the JWT as password
"""

import time
import base64
import json as json_mod
import ssl
import asyncpg
import aiohttp
from typing import Any, Optional
from server.config import (
    LAKEBASE_ENDPOINT_HOST,
    LAKEBASE_ENDPOINT_NAME,
    READ_REPLICA_ENDPOINT_HOST,
    READ_REPLICA_ENDPOINT_NAME,
    DATABASE_NAME,
    get_oauth_token,
    get_workspace_host,
)


def _extract_sub_from_jwt(token: str) -> str:
    """Extract the 'sub' claim from a JWT token without verification."""
    try:
        parts = token.split(".")
        if len(parts) >= 2:
            payload = parts[1]
            padding = 4 - len(payload) % 4
            if padding != 4:
                payload += "=" * padding
            decoded = base64.urlsafe_b64decode(payload)
            claims = json_mod.loads(decoded)
            return claims.get("sub", "")
    except Exception:
        pass
    return ""


async def _get_db_credential(endpoint_name: str = LAKEBASE_ENDPOINT_NAME) -> tuple[str, str]:
    """
    Get a short-lived database credential token via the Databricks API.

    Returns:
        Tuple of (db_token, db_user) where db_user is extracted from the
        credential token's 'sub' claim.
    """
    workspace_host = get_workspace_host()
    auth_token = get_oauth_token()

    cred_url = f"{workspace_host}/api/2.0/postgres/credentials"
    async with aiohttp.ClientSession() as session:
        async with session.post(
            cred_url,
            headers={
                "Authorization": f"Bearer {auth_token}",
                "Content-Type": "application/json",
            },
            json={"endpoint": endpoint_name},
        ) as resp:
            data = await resp.json()
            token = data.get("token")
            if not token:
                raise Exception(f"Failed to get database credential: {data}")
            db_user = _extract_sub_from_jwt(token)
            if not db_user:
                db_user = "unknown"
            return token, db_user


async def sql_query(
    query: str,
    params: Optional[list] = None,
) -> dict[str, Any]:
    """
    Execute a SQL query using asyncpg direct PostgreSQL connection to the primary endpoint.
    """
    return await _sql_query_on_host(
        LAKEBASE_ENDPOINT_HOST, LAKEBASE_ENDPOINT_NAME, query, params
    )


async def sql_query_replica(
    query: str,
    params: Optional[list] = None,
) -> dict[str, Any]:
    """
    Execute a SQL query using asyncpg direct PostgreSQL connection to the read replica.
    Used for cold start demo since the read replica scales to zero.
    """
    return await _sql_query_on_host(
        READ_REPLICA_ENDPOINT_HOST, READ_REPLICA_ENDPOINT_NAME, query, params
    )


async def _sql_query_on_host(
    host: str,
    endpoint_name: str,
    query: str,
    params: Optional[list] = None,
) -> dict[str, Any]:
    """Execute a SQL query against a specific Lakebase endpoint."""
    start = time.time()
    try:
        db_token, db_user = await _get_db_credential(endpoint_name)

        ssl_ctx = ssl.create_default_context()
        ssl_ctx.check_hostname = False
        ssl_ctx.verify_mode = ssl.CERT_NONE

        conn = await asyncpg.connect(
            host=host,
            port=5432,
            user=db_user,
            password=db_token,
            database=DATABASE_NAME,
            ssl=ssl_ctx,
        )
        try:
            if params:
                rows = await conn.fetch(query, *params)
            else:
                rows = await conn.fetch(query)
            latency_ms = (time.time() - start) * 1000

            result_rows = [dict(row) for row in rows]
            return {
                "rows": result_rows,
                "status": 200,
                "latency_ms": round(latency_ms, 2),
            }
        finally:
            await conn.close()
    except Exception as e:
        latency_ms = (time.time() - start) * 1000
        return {
            "rows": [],
            "status": 400,
            "latency_ms": round(latency_ms, 2),
            "error": str(e),
        }


async def get_endpoint_status(workspace_host: str, token: str, endpoint_name: str = LAKEBASE_ENDPOINT_NAME) -> dict[str, Any]:
    """
    Check a Lakebase endpoint status via the Databricks API.
    Returns the endpoint state: ACTIVE, IDLE, STARTING, etc.
    """
    url = f"{workspace_host}/api/2.0/postgres/{endpoint_name}"
    headers = {
        "Authorization": f"Bearer {token}",
    }

    start = time.time()
    async with aiohttp.ClientSession() as session:
        async with session.get(url, headers=headers) as resp:
            latency_ms = (time.time() - start) * 1000
            data = await resp.json()
            return {
                "data": data,
                "status": resp.status,
                "latency_ms": round(latency_ms, 2),
            }


async def get_all_endpoints_status(workspace_host: str, token: str) -> dict[str, Any]:
    """
    Get status of both primary and read replica endpoints.
    """
    primary = await get_endpoint_status(workspace_host, token, LAKEBASE_ENDPOINT_NAME)
    replica = await get_endpoint_status(workspace_host, token, READ_REPLICA_ENDPOINT_NAME)
    return {"primary": primary, "replica": replica}
