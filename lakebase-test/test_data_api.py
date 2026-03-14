"""
Lakebase Data API Test Script
==============================
Tests CRUD operations against the Lakebase Data API (PostgREST-compatible REST interface).

Uses a service principal (data-api-tester) for authentication since the Data API
does not allow the database owner identity to be used directly.

Usage:
  python3 test_data_api.py
"""

import json
import os
import sys
import requests

# ─── Configuration ───────────────────────────────────────────────────────────

DATA_API_BASE = "https://ep-gentle-fog-d2inpl41.database.us-east-1.cloud.databricks.com/api/2.0/workspace/7474644659735139/rest/sreebase_app"
SCHEMA = "public"

# Service principal credentials (data-api-tester)
WORKSPACE_URL = "https://fevm-sree-lakebase.cloud.databricks.com"
SP_CLIENT_ID = "6749e96b-f758-4257-a245-7b2667c39f71"
SP_SECRET = os.environ.get("SP_SECRET", "")

# ─── Helpers ─────────────────────────────────────────────────────────────────

def get_sp_oauth_token() -> str:
    """Get a workspace OAuth token using service principal M2M auth."""
    resp = requests.post(
        f"{WORKSPACE_URL}/oidc/v1/token",
        data={
            "grant_type": "client_credentials",
            "client_id": SP_CLIENT_ID,
            "client_secret": SP_SECRET,
            "scope": "all-apis",
        },
    )
    if not resp.ok:
        print(f"ERROR: Failed to get SP OAuth token: {resp.text}")
        sys.exit(1)
    return resp.json()["access_token"]


def api_url(table: str, query_params: str = "") -> str:
    """Build a full Data API URL for a table."""
    url = f"{DATA_API_BASE}/{SCHEMA}/{table}"
    if query_params:
        url += f"?{query_params}"
    return url


def print_result(label: str, resp: requests.Response):
    """Pretty-print an API response."""
    status = resp.status_code
    marker = "PASS" if 200 <= status < 300 else "FAIL"
    print(f"\n[{marker}] {label} (HTTP {status})")
    try:
        data = resp.json()
        print(json.dumps(data, indent=2)[:1000])
    except Exception:
        print(resp.text[:500])


# ─── Test Cases ──────────────────────────────────────────────────────────────

def test_read_all(headers: dict):
    """GET: Read all customers (with limit)."""
    resp = requests.get(api_url("customers", "limit=5"), headers=headers)
    print_result("READ all customers (limit=5)", resp)
    return resp.ok


def test_read_filtered(headers: dict):
    """GET: Read with filtering, column selection, and sorting."""
    resp = requests.get(
        api_url("customers", "order=id.asc&limit=3&select=id,name,email"),
        headers=headers,
    )
    print_result("READ filtered (top 3, select columns, sorted by id)", resp)
    return resp.ok


def test_insert(headers: dict) -> int | None:
    """POST: Insert a new customer, return inserted id."""
    new_customer = {
        "name": "Data API Test User",
        "email": "dataapi-test@example.com",
    }
    h = {**headers, "Content-Type": "application/json", "Prefer": "return=representation"}
    resp = requests.post(api_url("customers"), headers=h, json=new_customer)
    print_result("INSERT new customer", resp)
    if resp.ok:
        rows = resp.json()
        if rows:
            return rows[0]["id"]
    return None


def test_update(headers: dict, customer_id: int):
    """PATCH: Update the test customer."""
    update_data = {"name": "Data API Test User (Updated)"}
    h = {**headers, "Content-Type": "application/json", "Prefer": "return=representation"}
    resp = requests.patch(
        api_url("customers", f"id=eq.{customer_id}"),
        headers=h,
        json=update_data,
    )
    print_result(f"UPDATE customer id={customer_id}", resp)
    return resp.ok


def test_read_single(headers: dict, customer_id: int):
    """GET: Read a single customer by id."""
    resp = requests.get(api_url("customers", f"id=eq.{customer_id}"), headers=headers)
    print_result(f"READ single customer id={customer_id}", resp)
    return resp.ok


def test_delete(headers: dict, customer_id: int):
    """DELETE: Remove the test customer."""
    h = {**headers, "Prefer": "return=representation"}
    resp = requests.delete(
        api_url("customers", f"id=eq.{customer_id}"),
        headers=h,
    )
    print_result(f"DELETE customer id={customer_id}", resp)
    return resp.ok


def test_join(headers: dict):
    """GET: Read with embedded join (customers -> orders via FK)."""
    resp = requests.get(
        api_url("customers", "select=id,name,orders(id,total,status,created_at)&limit=3"),
        headers=headers,
    )
    print_result("JOIN customers with orders (embedded)", resp)
    return resp.ok


def test_aggregate(headers: dict):
    """GET: Test aggregate query on orders."""
    resp = requests.get(
        api_url("orders", "select=count()"),
        headers=headers,
    )
    print_result("AGGREGATE order count", resp)
    return resp.ok


# ─── Main ────────────────────────────────────────────────────────────────────

def main():
    print("=" * 60)
    print("Lakebase Data API Test")
    print("=" * 60)
    print(f"Endpoint:  {DATA_API_BASE}")
    print(f"Identity:  Service Principal ({SP_CLIENT_ID})")

    # Get OAuth token via M2M auth
    print("\nFetching OAuth token (service principal M2M)...")
    token = get_sp_oauth_token()
    headers = {"Authorization": f"Bearer {token}"}
    print("Token acquired.")

    results = {}

    # 1. Read tests
    results["read_all"] = test_read_all(headers)
    if not results["read_all"]:
        print("\nData API returned an error. Check role grants.")
        sys.exit(1)

    results["read_filtered"] = test_read_filtered(headers)

    # 2. Insert
    inserted_id = test_insert(headers)
    results["insert"] = inserted_id is not None

    if inserted_id:
        # 3. Read back the inserted record
        results["read_single"] = test_read_single(headers, inserted_id)

        # 4. Update
        results["update"] = test_update(headers, inserted_id)

        # 5. Verify update
        results["read_after_update"] = test_read_single(headers, inserted_id)

        # 6. Delete (cleanup)
        results["delete"] = test_delete(headers, inserted_id)

    # 7. Join / embedded resources
    results["join"] = test_join(headers)

    # 8. Aggregates
    results["aggregate"] = test_aggregate(headers)

    # Summary
    print("\n" + "=" * 60)
    print("SUMMARY")
    print("=" * 60)
    passed = sum(1 for v in results.values() if v)
    total = len(results)
    for name, ok in results.items():
        print(f"  {'PASS' if ok else 'FAIL'}  {name}")
    print(f"\n  {passed}/{total} tests passed")
    print("=" * 60)


if __name__ == "__main__":
    main()
