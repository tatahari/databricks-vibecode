"""
API routes for the Lakebase Cold Start Demo app.

Uses the app's service principal credentials for all database operations.
The service principal must have a LAKEBASE_OAUTH_V1 role registered via
the Lakebase API with appropriate table grants.
"""

import time
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from server.config import (
    get_oauth_token,
    get_workspace_host,
    READ_REPLICA_ENDPOINT_NAME,
)
from server.data_api import (
    sql_query,
    sql_query_replica,
    get_endpoint_status,
    get_all_endpoints_status,
)
from server.loadtest import load_test_manager

router = APIRouter(prefix="/api")


# ----- Request Models -----


class InsertCustomerRequest(BaseModel):
    name: str
    email: str
    tier: str = "free"


class InsertOrderRequest(BaseModel):
    customer_id: int
    total: float
    status: str = "pending"


# ----- Endpoints -----


@router.get("/status")
async def check_status():
    """Check the primary Lakebase endpoint status."""
    try:
        token = get_oauth_token()
        workspace_host = get_workspace_host()
        result = await get_endpoint_status(workspace_host, token)

        if result["status"] != 200:
            raise HTTPException(
                status_code=result["status"],
                detail=f"Failed to get endpoint status: {result['data']}",
            )

        endpoint_data = result["data"]
        state = endpoint_data.get("status", {}).get("current_state", "UNKNOWN")

        return {
            "state": state,
            "endpoint_name": endpoint_data.get("name", ""),
            "latency_ms": result["latency_ms"],
            "raw": endpoint_data,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/replica-status")
async def check_replica_status():
    """Check the read replica endpoint status (used for cold start demo)."""
    try:
        token = get_oauth_token()
        workspace_host = get_workspace_host()
        result = await get_endpoint_status(
            workspace_host, token, READ_REPLICA_ENDPOINT_NAME
        )

        if result["status"] != 200:
            raise HTTPException(
                status_code=result["status"],
                detail=f"Failed to get replica status: {result['data']}",
            )

        endpoint_data = result["data"]
        ep_status = endpoint_data.get("status", {})
        state = ep_status.get("current_state", "UNKNOWN")

        return {
            "state": state,
            "endpoint_name": endpoint_data.get("name", ""),
            "endpoint_type": ep_status.get("endpoint_type", ""),
            "host": ep_status.get("hosts", {}).get("host", ""),
            "min_cu": ep_status.get("autoscaling_limit_min_cu", 0),
            "max_cu": ep_status.get("autoscaling_limit_max_cu", 0),
            "suspend_timeout": ep_status.get("suspend_timeout_duration", ""),
            "latency_ms": result["latency_ms"],
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/all-endpoints")
async def all_endpoints():
    """Get status of all Lakebase endpoints (primary + read replica) with autoscaling info."""
    try:
        token = get_oauth_token()
        workspace_host = get_workspace_host()
        result = await get_all_endpoints_status(workspace_host, token)

        endpoints = []
        for key in ["primary", "replica"]:
            ep_result = result[key]
            if ep_result["status"] == 200:
                ep_data = ep_result["data"]
                ep_status = ep_data.get("status", {})
                endpoints.append({
                    "name": ep_data.get("name", ""),
                    "label": "Primary (Read-Write)" if key == "primary" else "Read Replica",
                    "state": ep_status.get("current_state", "UNKNOWN"),
                    "endpoint_type": ep_status.get("endpoint_type", ""),
                    "host": ep_status.get("hosts", {}).get("host", ""),
                    "min_cu": ep_status.get("autoscaling_limit_min_cu", 0),
                    "max_cu": ep_status.get("autoscaling_limit_max_cu", 0),
                    "suspend_timeout": ep_status.get("suspend_timeout_duration", ""),
                })

        return {"endpoints": endpoints}
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/insert-customer")
async def insert_customer(req: InsertCustomerRequest):
    """Insert a new customer via Lakebase asyncpg."""
    try:
        query = "INSERT INTO customers (name, email, tier) VALUES ($1, $2, $3) RETURNING *"
        result = await sql_query(query, [req.name, req.email, req.tier])

        if result["status"] != 200:
            raise HTTPException(
                status_code=result["status"],
                detail=f"Insert failed: {result.get('error', 'Unknown error')}",
            )

        # Show the query with actual values substituted for display
        display_query = f"INSERT INTO customers (name, email, tier)\nVALUES ('{req.name}', '{req.email}', '{req.tier}')\nRETURNING *"

        return {
            "success": True,
            "data": result["rows"],
            "latency_ms": result["latency_ms"],
            "query": display_query,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/insert-order")
async def insert_order(req: InsertOrderRequest):
    """Insert a new order via Lakebase asyncpg."""
    try:
        query = "INSERT INTO orders (customer_id, total, status) VALUES ($1, $2, $3) RETURNING *"
        result = await sql_query(query, [req.customer_id, req.total, req.status])

        if result["status"] != 200:
            raise HTTPException(
                status_code=result["status"],
                detail=f"Insert failed: {result.get('error', 'Unknown error')}",
            )

        display_query = f"INSERT INTO orders (customer_id, total, status)\nVALUES ({req.customer_id}, {req.total}, '{req.status}')\nRETURNING *"

        return {
            "success": True,
            "data": result["rows"],
            "latency_ms": result["latency_ms"],
            "query": display_query,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/customers")
async def list_customers():
    """List recent customers via Lakebase asyncpg."""
    try:
        query = "SELECT * FROM customers ORDER BY id DESC LIMIT 20"
        result = await sql_query(query)

        if result["status"] != 200:
            raise HTTPException(
                status_code=result["status"],
                detail=f"Query failed: {result.get('error', 'Unknown error')}",
            )

        return {
            "data": result["rows"],
            "latency_ms": result["latency_ms"],
            "query": query,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/orders")
async def list_orders():
    """List recent orders via Lakebase asyncpg."""
    try:
        query = "SELECT * FROM orders ORDER BY id DESC LIMIT 20"
        result = await sql_query(query)

        if result["status"] != 200:
            raise HTTPException(
                status_code=result["status"],
                detail=f"Query failed: {result.get('error', 'Unknown error')}",
            )

        return {
            "data": result["rows"],
            "latency_ms": result["latency_ms"],
            "query": query,
        }
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.post("/wake-test")
async def wake_test():
    """
    Cold start test: queries the READ REPLICA (which scales to zero).
    Returns the SQL query, timing, and endpoint state transitions.
    """
    demo_query = """SELECT c.tier,
       COUNT(DISTINCT c.id) AS customers,
       COUNT(o.id)          AS orders,
       SUM(o.total)         AS total_revenue,
       ROUND(AVG(o.total)::numeric, 2) AS avg_order_value
  FROM customers c
  JOIN orders o ON c.id = o.customer_id
 GROUP BY c.tier
 ORDER BY total_revenue DESC"""

    try:
        token = get_oauth_token()
        workspace_host = get_workspace_host()

        # Step 1: Check initial read replica status
        status_result = await get_endpoint_status(
            workspace_host, token, READ_REPLICA_ENDPOINT_NAME
        )
        initial_state = "UNKNOWN"
        if status_result["status"] == 200:
            initial_state = (
                status_result["data"]
                .get("status", {})
                .get("current_state", "UNKNOWN")
            )

        # Step 2: Run the query on the read replica (triggers wake-up if idle)
        overall_start = time.time()
        query_result = await sql_query_replica(demo_query)
        overall_latency_ms = (time.time() - overall_start) * 1000

        # Step 3: Check final status
        final_status_result = await get_endpoint_status(
            workspace_host, token, READ_REPLICA_ENDPOINT_NAME
        )
        final_state = "UNKNOWN"
        if final_status_result["status"] == 200:
            final_state = (
                final_status_result["data"]
                .get("status", {})
                .get("current_state", "UNKNOWN")
            )

        row_count = len(query_result.get("rows", []))

        return {
            "initial_status": initial_state,
            "final_status": final_state,
            "latency_ms": round(overall_latency_ms, 2),
            "data_api_latency_ms": query_result["latency_ms"],
            "row_count": row_count,
            "rows": query_result.get("rows", []),
            "query": demo_query,
            "endpoint": "read-replica-1",
            "endpoint_host": "ep-dark-sky-d2i231x1.database.us-east-1.cloud.databricks.com",
            "success": query_result["status"] == 200,
        }
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


# ----- Load Test Endpoints -----


@router.post("/loadtest/start")
async def loadtest_start():
    """Start a real load test against the read replica."""
    try:
        result = await load_test_manager.start()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/loadtest/status")
async def loadtest_status():
    """Get current load test metrics and history."""
    return load_test_manager.get_status()


@router.post("/loadtest/stop")
async def loadtest_stop():
    """Stop the running load test."""
    try:
        result = await load_test_manager.stop()
        return result
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))
