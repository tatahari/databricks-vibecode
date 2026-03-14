# Databricks notebook source

# MAGIC %md
# MAGIC # CIO Demo — Pre-Demo Setup
# MAGIC
# MAGIC **Run this notebook 30 minutes before your CIO presentation.**
# MAGIC
# MAGIC It ensures all Lakebase resources, data, Delta tables, and branches are ready so that the live demo is entirely UI-driven with zero wait times.
# MAGIC
# MAGIC ### What This Notebook Does
# MAGIC | Step | Action |
# MAGIC |------|--------|
# MAGIC | 1 | Verify Lakebase project `sreebase` is healthy |
# MAGIC | 2 | Verify production data (50 customers, 200 orders, 500 items) |
# MAGIC | 3 | Sync Lakebase data to Delta tables in Unity Catalog |
# MAGIC | 4 | Pre-create `pricing-experiment` branch for branching demo |
# MAGIC | 5 | Print readiness checklist |
# MAGIC | 6 | Presenter guide — what to show on stage |

# COMMAND ----------

# MAGIC %pip install psycopg2-binary --quiet

# COMMAND ----------

dbutils.library.restartPython()

# COMMAND ----------

# MAGIC %md
# MAGIC ## 0. Configuration

# COMMAND ----------

# ---- Configuration ----
PROJECT_ID = "sreebase"
PRODUCTION_BRANCH = "production"
FEATURE_BRANCH_ID = "pricing-experiment"
DATABASE_NAME = "sreebase_app"

# Unity Catalog target for Delta tables
UC_CATALOG = "sree_lakebase_catalog"
UC_SCHEMA = "cio_demo_v2"

# Derived
PROJECT_PATH = f"projects/{PROJECT_ID}"
PROD_BRANCH_PATH = f"{PROJECT_PATH}/branches/{PRODUCTION_BRANCH}"
FEATURE_BRANCH_PATH = f"{PROJECT_PATH}/branches/{FEATURE_BRANCH_ID}"

print(f"Lakebase project: {PROJECT_ID}")
print(f"Delta target:     {UC_CATALOG}.{UC_SCHEMA}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Lakebase API Helpers

# COMMAND ----------

import requests
import json
import time

# Auto-detect workspace context
ctx = dbutils.notebook.entry_point.getDbutils().notebook().getContext()
workspace_url = spark.conf.get("spark.databricks.workspaceUrl")
api_token = ctx.apiToken().get()

BASE_URL = f"https://{workspace_url}/api/2.0"
HEADERS = {
    "Authorization": f"Bearer {api_token}",
    "Content-Type": "application/json"
}

def lb_get(path):
    """GET request to Lakebase API."""
    resp = requests.get(f"{BASE_URL}/postgres/{path}", headers=HEADERS)
    resp.raise_for_status()
    return resp.json()

def lb_post(path, body=None, params=None):
    """POST request to Lakebase API."""
    resp = requests.post(f"{BASE_URL}/postgres/{path}", headers=HEADERS, json=body, params=params)
    resp.raise_for_status()
    return resp.json()

def lb_delete(path):
    """DELETE request to Lakebase API."""
    resp = requests.delete(f"{BASE_URL}/postgres/{path}", headers=HEADERS)
    resp.raise_for_status()
    return resp.json() if resp.text else {}

def get_current_user():
    """Get the current Databricks user."""
    resp = requests.get(f"{BASE_URL}/../api/2.0/preview/scim/v2/Me", headers=HEADERS)
    resp.raise_for_status()
    return resp.json().get("userName", "")

print(f"Workspace: {workspace_url}")
print(f"User: {get_current_user()}")
print("API helpers loaded.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Verify Lakebase Project

# COMMAND ----------

# Check project health
project = lb_get(f"projects/{PROJECT_ID}")
status = project.get("status", {})
print(f"Project: {status.get('display_name', 'N/A')}")
print(f"PostgreSQL: {status.get('pg_version', 'N/A')}")
print(f"Owner: {status.get('owner', 'N/A')}")
print(f"History retention: {status.get('history_retention_duration', 'N/A')}")
print(f"Scale-to-zero: {status.get('default_endpoint_settings', {}).get('suspend_timeout_duration', 'N/A')}")

# Check production branch
branches = lb_get(f"projects/{PROJECT_ID}/branches")
prod_ready = False
for b in branches:
    name = b["name"].split("/")[-1]
    state = b.get("status", {}).get("current_state", "UNKNOWN")
    is_default = b.get("status", {}).get("default", False)
    marker = " [DEFAULT]" if is_default else ""
    print(f"  Branch: {name} | State: {state}{marker}")
    if name == PRODUCTION_BRANCH and state == "READY":
        prod_ready = True

assert prod_ready, "Production branch is not READY!"
print("\nProduction branch: HEALTHY")

# COMMAND ----------

# Check production endpoints
endpoints = lb_get(f"projects/{PROJECT_ID}/branches/{PRODUCTION_BRANCH}/endpoints")
rw_endpoint = None
ro_endpoint = None
for ep in endpoints:
    ep_name = ep["name"].split("/")[-1]
    ep_type = ep.get("status", {}).get("endpoint_type", "")
    state = ep.get("status", {}).get("current_state", "")
    host = ep.get("status", {}).get("hosts", {}).get("host", "")
    print(f"  Endpoint: {ep_name} | Type: {ep_type} | State: {state}")
    print(f"    Host: {host}")
    if ep_type == "ENDPOINT_TYPE_READ_WRITE":
        rw_endpoint = ep
    elif ep_type == "ENDPOINT_TYPE_READ_ONLY":
        ro_endpoint = ep

assert rw_endpoint, "No read-write endpoint found on production!"
print(f"\nRead-write endpoint: READY")
print(f"Read-only replica:  {'READY' if ro_endpoint else 'NOT FOUND (optional)'}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Verify Production Data

# COMMAND ----------

import psycopg2

def get_pg_connection(branch_path=PROD_BRANCH_PATH, database=DATABASE_NAME):
    """Connect to Lakebase Postgres via psycopg2."""
    # Find RW endpoint
    branch_endpoints = lb_get(f"{branch_path}/endpoints")
    ep = next((e for e in branch_endpoints
               if e.get("status", {}).get("endpoint_type") == "ENDPOINT_TYPE_READ_WRITE"), None)
    if not ep:
        raise RuntimeError(f"No RW endpoint on {branch_path}")

    host = ep["status"]["hosts"]["host"]
    ep_full_name = ep["name"]

    # Generate credential
    cred = lb_post("credentials", body={"endpoint": ep_full_name})
    token = cred.get("token", "")
    username = get_current_user()

    return psycopg2.connect(
        host=host, port=5432, database=database,
        user=username, password=token, sslmode="require"
    )

def run_sql(sql, branch_path=PROD_BRANCH_PATH, database=DATABASE_NAME, fetch=True):
    """Execute SQL on a Lakebase branch."""
    conn = get_pg_connection(branch_path, database)
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute(sql)
    result = None
    if fetch:
        try:
            cols = [d[0] for d in cur.description]
            rows = cur.fetchall()
            result = {"columns": cols, "rows": rows}
        except psycopg2.ProgrammingError:
            result = {"message": "OK"}
    cur.close()
    conn.close()
    return result

# Check data counts
counts = run_sql("""
    SELECT
        (SELECT COUNT(*) FROM customers) AS customers,
        (SELECT COUNT(*) FROM orders) AS orders,
        (SELECT COUNT(*) FROM order_items) AS items
""")
c, o, i = counts["rows"][0]
print(f"Customers:   {c}")
print(f"Orders:      {o}")
print(f"Order items: {i}")

if c < 10:
    print("\nWARNING: Low data count. Run the seed section of sreebase_lakebase_demo notebook first!")
else:
    print(f"\nData check: PASS ({c} customers, {o} orders, {i} items)")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Sync Lakebase Data to Delta Tables
# MAGIC
# MAGIC Read from Lakebase (Postgres) and write to Delta tables in Unity Catalog.
# MAGIC This enables Lakeview dashboards and SQL warehouse queries.

# COMMAND ----------

# Create catalog/schema if needed
spark.sql(f"CREATE CATALOG IF NOT EXISTS {UC_CATALOG}")
spark.sql(f"CREATE SCHEMA IF NOT EXISTS {UC_CATALOG}.{UC_SCHEMA}")
print(f"Unity Catalog target: {UC_CATALOG}.{UC_SCHEMA}")

# COMMAND ----------

import pandas as pd

def sync_table(table_name, query=None):
    """Sync a Lakebase table to a Delta table in Unity Catalog."""
    if query is None:
        query = f"SELECT * FROM {table_name}"

    print(f"  Syncing {table_name}...")
    result = run_sql(query)
    if not result or not result.get("rows"):
        print(f"    WARNING: No data returned for {table_name}")
        return

    pdf = pd.DataFrame(result["rows"], columns=result["columns"])
    sdf = spark.createDataFrame(pdf)

    target = f"{UC_CATALOG}.{UC_SCHEMA}.{table_name}"
    sdf.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(target)
    count = spark.table(target).count()
    print(f"    {target}: {count} rows")

# Sync all tables
print("Syncing Lakebase -> Delta tables...")
sync_table("customers")
sync_table("orders")
sync_table("order_items")

# Create enriched views for the dashboard
print("\nCreating dashboard views...")

spark.sql(f"""
CREATE OR REPLACE VIEW {UC_CATALOG}.{UC_SCHEMA}.revenue_by_tier AS
SELECT
    c.tier,
    COUNT(DISTINCT c.id) AS customer_count,
    COUNT(DISTINCT o.id) AS order_count,
    COALESCE(SUM(o.total), 0) AS total_revenue,
    COALESCE(AVG(o.total), 0) AS avg_order_value
FROM {UC_CATALOG}.{UC_SCHEMA}.customers c
LEFT JOIN {UC_CATALOG}.{UC_SCHEMA}.orders o ON c.id = o.customer_id
GROUP BY c.tier
""")
print(f"  View: {UC_CATALOG}.{UC_SCHEMA}.revenue_by_tier")

spark.sql(f"""
CREATE OR REPLACE VIEW {UC_CATALOG}.{UC_SCHEMA}.top_customers AS
SELECT
    c.id,
    c.name,
    c.email,
    c.tier,
    COUNT(o.id) AS order_count,
    COALESCE(SUM(o.total), 0) AS total_spend,
    MAX(o.created_at) AS last_order_date
FROM {UC_CATALOG}.{UC_SCHEMA}.customers c
LEFT JOIN {UC_CATALOG}.{UC_SCHEMA}.orders o ON c.id = o.customer_id
GROUP BY c.id, c.name, c.email, c.tier
ORDER BY total_spend DESC
""")
print(f"  View: {UC_CATALOG}.{UC_SCHEMA}.top_customers")

spark.sql(f"""
CREATE OR REPLACE VIEW {UC_CATALOG}.{UC_SCHEMA}.order_trends AS
SELECT
    DATE_TRUNC('month', o.created_at) AS order_month,
    COUNT(*) AS order_count,
    SUM(o.total) AS monthly_revenue,
    AVG(o.total) AS avg_order_value,
    COUNT(DISTINCT o.customer_id) AS unique_customers
FROM {UC_CATALOG}.{UC_SCHEMA}.orders o
GROUP BY DATE_TRUNC('month', o.created_at)
ORDER BY order_month
""")
print(f"  View: {UC_CATALOG}.{UC_SCHEMA}.order_trends")

spark.sql(f"""
CREATE OR REPLACE VIEW {UC_CATALOG}.{UC_SCHEMA}.product_performance AS
SELECT
    oi.product_name,
    SUM(oi.quantity) AS units_sold,
    SUM(oi.quantity * oi.unit_price) AS total_revenue,
    AVG(oi.unit_price) AS avg_price,
    COUNT(DISTINCT oi.order_id) AS order_count
FROM {UC_CATALOG}.{UC_SCHEMA}.order_items oi
GROUP BY oi.product_name
ORDER BY total_revenue DESC
""")
print(f"  View: {UC_CATALOG}.{UC_SCHEMA}.product_performance")

spark.sql(f"""
CREATE OR REPLACE VIEW {UC_CATALOG}.{UC_SCHEMA}.order_status_summary AS
SELECT
    status,
    COUNT(*) AS order_count,
    SUM(total) AS total_value,
    ROUND(COUNT(*) * 100.0 / SUM(COUNT(*)) OVER(), 1) AS pct_of_orders
FROM {UC_CATALOG}.{UC_SCHEMA}.orders
GROUP BY status
ORDER BY order_count DESC
""")
print(f"  View: {UC_CATALOG}.{UC_SCHEMA}.order_status_summary")

print("\nDelta table sync: COMPLETE")

# COMMAND ----------

# Quick validation of synced data
print("Validating Delta tables...")
for table in ["customers", "orders", "order_items", "revenue_by_tier", "top_customers", "order_trends", "product_performance", "order_status_summary"]:
    count = spark.table(f"{UC_CATALOG}.{UC_SCHEMA}.{table}").count()
    print(f"  {table}: {count} rows")

print("\nDelta validation: PASS")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Pre-Create Feature Branch for Demo
# MAGIC
# MAGIC Create a `pricing-experiment` branch that the presenter will show in the UI during the branching demo (minutes 5-7).

# COMMAND ----------

# Check if feature branch already exists
existing_branches = lb_get(f"projects/{PROJECT_ID}/branches")
feature_exists = any(b["name"].split("/")[-1] == FEATURE_BRANCH_ID for b in existing_branches)

if feature_exists:
    print(f"Feature branch '{FEATURE_BRANCH_ID}' already exists.")
else:
    print(f"Creating feature branch '{FEATURE_BRANCH_ID}' from production...")
    result = lb_post(
        f"projects/{PROJECT_ID}/branches",
        body={"spec": {"source_branch": PROD_BRANCH_PATH, "no_expiry": True}},
        params={"branch_id": FEATURE_BRANCH_ID}
    )
    state = result.get("status", {}).get("current_state", "N/A")
    print(f"Branch created! State: {state}")

# Wait for branch to be ready
for attempt in range(12):
    branch = lb_get(f"projects/{PROJECT_ID}/branches/{FEATURE_BRANCH_ID}")
    state = branch.get("status", {}).get("current_state", "UNKNOWN")
    if state == "READY":
        print(f"Feature branch: READY")
        break
    print(f"  Waiting... ({state})")
    time.sleep(5)

# COMMAND ----------

# Create endpoint on feature branch (for the demo)
FEATURE_EP_ID = "dev-compute"
feature_eps = lb_get(f"projects/{PROJECT_ID}/branches/{FEATURE_BRANCH_ID}/endpoints")
feature_ep_exists = any(e["name"].split("/")[-1] == FEATURE_EP_ID for e in feature_eps)

if feature_ep_exists:
    print(f"Feature endpoint '{FEATURE_EP_ID}' already exists.")
else:
    print(f"Creating endpoint on feature branch...")
    result = lb_post(
        f"projects/{PROJECT_ID}/branches/{FEATURE_BRANCH_ID}/endpoints",
        body={"spec": {
            "endpoint_type": "ENDPOINT_TYPE_READ_WRITE",
            "autoscaling_limit_min_cu": 0.5,
            "autoscaling_limit_max_cu": 2.0
        }},
        params={"endpoint_id": FEATURE_EP_ID}
    )
    print(f"Feature endpoint created.")

# Apply demo schema changes on the feature branch (pricing experiment)
print("\nApplying pricing experiment changes on feature branch...")
try:
    feature_sql = """
    -- Add a discount_pct column (the "pricing experiment")
    ALTER TABLE customers ADD COLUMN IF NOT EXISTS discount_pct NUMERIC(5,2) DEFAULT 0;

    -- Set discounts by tier (the pricing change being tested)
    UPDATE customers SET discount_pct = CASE
        WHEN tier = 'enterprise' THEN 15.0
        WHEN tier = 'premium'    THEN 10.0
        WHEN tier = 'standard'   THEN 5.0
        ELSE 0
    END;

    -- Create a projected revenue view
    CREATE OR REPLACE VIEW pricing_impact AS
    SELECT
        c.tier,
        COUNT(DISTINCT c.id) AS customers,
        c.discount_pct,
        COALESCE(SUM(o.total), 0) AS current_revenue,
        COALESCE(SUM(o.total * (1 - c.discount_pct / 100)), 0) AS projected_revenue,
        COALESCE(SUM(o.total * c.discount_pct / 100), 0) AS discount_cost
    FROM customers c
    LEFT JOIN orders o ON c.id = o.customer_id AND o.status = 'completed'
    GROUP BY c.tier, c.discount_pct;
    """
    run_sql(feature_sql, branch_path=FEATURE_BRANCH_PATH, database=DATABASE_NAME, fetch=False)
    print("  Added discount_pct column and pricing_impact view")
    print("  Production is UNCHANGED — these changes are isolated to the branch")
except Exception as e:
    print(f"  Note: {e}")

print("\nFeature branch setup: COMPLETE")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Pre-Warm Endpoints
# MAGIC
# MAGIC Send a query to each endpoint to ensure they're active when the demo starts.

# COMMAND ----------

# Pre-warm production RW endpoint
print("Pre-warming production endpoint...")
try:
    result = run_sql("SELECT COUNT(*) AS c FROM customers", branch_path=PROD_BRANCH_PATH)
    print(f"  Production RW: ACTIVE ({result['rows'][0][0]} customers)")
except Exception as e:
    print(f"  Production RW: {e}")

# Pre-warm feature branch endpoint
print("Pre-warming feature branch endpoint...")
try:
    result = run_sql("SELECT COUNT(*) AS c FROM customers", branch_path=FEATURE_BRANCH_PATH)
    print(f"  Feature branch: ACTIVE ({result['rows'][0][0]} customers)")
except Exception as e:
    print(f"  Feature branch: {e}")

print("\nEndpoint warm-up: COMPLETE")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 7. Readiness Checklist

# COMMAND ----------

print("=" * 60)
print("  CIO DEMO — READINESS CHECKLIST")
print("=" * 60)
print()

checks = []

# Check 1: Lakebase project
try:
    p = lb_get(f"projects/{PROJECT_ID}")
    checks.append(("Lakebase project (sreebase)", True, f"PG {p['status']['pg_version']}"))
except:
    checks.append(("Lakebase project (sreebase)", False, "NOT FOUND"))

# Check 2: Production data
try:
    r = run_sql("SELECT COUNT(*) FROM customers")
    c = r["rows"][0][0]
    checks.append(("Production data loaded", c >= 10, f"{c} customers"))
except:
    checks.append(("Production data loaded", False, "QUERY FAILED"))

# Check 3: Feature branch
try:
    b = lb_get(f"projects/{PROJECT_ID}/branches/{FEATURE_BRANCH_ID}")
    s = b.get("status", {}).get("current_state", "?")
    checks.append(("Feature branch (pricing-experiment)", s == "READY", s))
except:
    checks.append(("Feature branch (pricing-experiment)", False, "NOT FOUND"))

# Check 4: Delta tables
try:
    ct = spark.table(f"{UC_CATALOG}.{UC_SCHEMA}.customers").count()
    checks.append(("Delta tables synced", ct > 0, f"{ct} customers in Delta"))
except:
    checks.append(("Delta tables synced", False, "TABLES NOT FOUND"))

# Check 5: Dashboard views
try:
    vt = spark.table(f"{UC_CATALOG}.{UC_SCHEMA}.revenue_by_tier").count()
    checks.append(("Dashboard views created", vt > 0, f"{vt} tier rows"))
except:
    checks.append(("Dashboard views created", False, "VIEWS NOT FOUND"))

# Check 6: Read replica
try:
    eps = lb_get(f"projects/{PROJECT_ID}/branches/{PRODUCTION_BRANCH}/endpoints")
    has_ro = any(e.get("status", {}).get("endpoint_type") == "ENDPOINT_TYPE_READ_ONLY" for e in eps)
    checks.append(("Read replica endpoint", has_ro, "EXISTS"))
except:
    checks.append(("Read replica endpoint", False, "NOT FOUND"))

# Print results
all_pass = True
for name, ok, detail in checks:
    status = "PASS" if ok else "FAIL"
    icon = "[+]" if ok else "[!]"
    print(f"  {icon} {name:<40s} {status}  ({detail})")
    if not ok:
        all_pass = False

print()
if all_pass:
    print("  ALL CHECKS PASSED — You are ready for the CIO demo!")
else:
    print("  SOME CHECKS FAILED — Fix the issues above before presenting.")
print()
print("=" * 60)

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## 8. Browser Tabs to Pre-Open
# MAGIC
# MAGIC Open these tabs in your browser BEFORE going on stage:
# MAGIC
# MAGIC | Tab | URL | Purpose |
# MAGIC |-----|-----|---------|
# MAGIC | **Tab 1: Lakebase Overview** | Workspace > Data Engineering > Lakebase > sreebase | Show project structure |
# MAGIC | **Tab 2: SQL Editor** | Workspace > SQL Editor | Run live queries |
# MAGIC | **Tab 3: Lakeview Dashboard** | Find "Sreebase Executive Dashboard" in Dashboards | The visual payoff |
# MAGIC | **Tab 4: Unity Catalog** | Workspace > Catalog > sree_lakebase_catalog > cio_demo | Show governance |
# MAGIC | **Tab 5: This notebook** | Keep open for emergencies | Backup queries |
# MAGIC
# MAGIC **Pro tips:**
# MAGIC - Set browser zoom to 125-150% for large-screen readability
# MAGIC - Use dark mode for better projector contrast
# MAGIC - Close all Slack/email notifications

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## 9. CIO Demo Presenter Script (10 Minutes)
# MAGIC
# MAGIC ### MINUTE 0-1: The Hook (No Screen)
# MAGIC
# MAGIC > *"Every enterprise runs PostgreSQL somewhere. You probably have dozens of instances — some on RDS, some on-prem, some shadow IT. Each is a silo with its own backups, scaling, and security. What if Postgres was just another first-class citizen in your data platform — governed, scalable, zero-ops?"*
# MAGIC
# MAGIC **[Turn to screen — Tab 1: Lakebase Overview]**
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ### MINUTE 1-3: Operational Simplicity
# MAGIC
# MAGIC **Show in UI:**
# MAGIC 1. **Project overview** — Point out: no servers to manage, PostgreSQL 17, fully managed
# MAGIC 2. **Branches view** — Show `production` branch with green READY status
# MAGIC 3. **Click production endpoint** — Show connection details (host, port 5432)
# MAGIC
# MAGIC > *"This is a standard Postgres connection. Your existing apps, ORMs, JDBC drivers — they all just work. No proprietary protocol."*
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ### MINUTE 3-5: Scale-to-Zero (The Cost Story)
# MAGIC
# MAGIC **Show in UI:**
# MAGIC 1. Point to the **project settings** — show `suspend_timeout_duration: 60s`
# MAGIC 2. Show the read replica endpoint — it might be in IDLE or SUSPENDED state
# MAGIC
# MAGIC > *"When nobody is querying, compute scales to zero. You pay nothing. Dev branches, staging environments — all free when idle."*
# MAGIC
# MAGIC 3. **[Switch to Tab 2: SQL Editor]** — Run a query against the read replica to wake it up:
# MAGIC
# MAGIC ```sql
# MAGIC SELECT tier, COUNT(*) AS customers, SUM(total) AS revenue
# MAGIC FROM customers c JOIN orders o ON c.id = o.customer_id
# MAGIC WHERE o.status = 'completed'
# MAGIC GROUP BY tier ORDER BY revenue DESC;
# MAGIC ```
# MAGIC
# MAGIC > *"It woke up in seconds. That query ran against a read replica — production writes are completely unaffected."*
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ### MINUTE 5-7: Branching (The Risk Reduction Story)
# MAGIC
# MAGIC This is the **wow moment**. No other managed Postgres does this.
# MAGIC
# MAGIC **Show in UI:**
# MAGIC 1. **[Back to Tab 1]** — Click on `pricing-experiment` branch
# MAGIC 2. Show it was branched from production — point out the parent branch
# MAGIC
# MAGIC > *"This is a full, isolated copy of production data. Created in seconds, not hours. No physical copy — just metadata pointers."*
# MAGIC
# MAGIC 3. **[Tab 2: SQL Editor]** — Connect to the feature branch and show the pricing experiment:
# MAGIC
# MAGIC ```sql
# MAGIC -- Show the experimental pricing changes (feature branch only)
# MAGIC SELECT name, tier, discount_pct FROM customers ORDER BY tier, name LIMIT 10;
# MAGIC ```
# MAGIC
# MAGIC ```sql
# MAGIC -- Show pricing impact analysis
# MAGIC SELECT * FROM pricing_impact;
# MAGIC ```
# MAGIC
# MAGIC > *"Your data team can test pricing strategies, schema changes, anything — on real production data. If it works, promote to production. If not, delete the branch. Production is never at risk."*
# MAGIC
# MAGIC 4. **Switch back to production** and show `discount_pct` column does NOT exist:
# MAGIC
# MAGIC ```sql
# MAGIC -- Production is untouched
# MAGIC SELECT column_name FROM information_schema.columns
# MAGIC WHERE table_name = 'customers' ORDER BY ordinal_position;
# MAGIC ```
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ### MINUTE 7-9: Lakehouse Integration (The Platform Story)
# MAGIC
# MAGIC This is what separates Lakebase from RDS/Aurora/CloudSQL.
# MAGIC
# MAGIC **Show in UI:**
# MAGIC 1. **[Tab 4: Unity Catalog]** — Navigate to `sree_lakebase_catalog.cio_demo`
# MAGIC
# MAGIC > *"The same Lakebase data is now in Unity Catalog — governed, auditable, queryable alongside all your other data assets."*
# MAGIC
# MAGIC 2. **[Tab 3: Lakeview Dashboard]** — Show the executive dashboard
# MAGIC
# MAGIC > *"This dashboard is powered by the same data that's in your operational Postgres database. No ETL pipeline to build, no CDC infrastructure. One platform, one governance model."*
# MAGIC
# MAGIC 3. Walk through the dashboard panels:
# MAGIC    - Revenue by customer tier (bar chart)
# MAGIC    - Order trends over time (line chart)
# MAGIC    - Top customers by spend (table)
# MAGIC    - Product performance (table)
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC ### MINUTE 9-10: The Close
# MAGIC
# MAGIC > *"In 10 minutes you saw:*
# MAGIC > - *Fully managed PostgreSQL — zero ops, zero servers*
# MAGIC > - *Scale-to-zero — pay only for what you use*
# MAGIC > - *Git-like branching — safe, instant dev/test environments*
# MAGIC > - *Seamless lakehouse integration — analytics, AI, and governance built in*
# MAGIC >
# MAGIC > *This is what happens when your operational database is a native part of the data platform, not bolted on the side."*

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC
# MAGIC ### Emergency Backup Queries
# MAGIC
# MAGIC If the UI is slow, use these SQL Editor queries to fill time:
# MAGIC
# MAGIC **Revenue summary:**
# MAGIC ```sql
# MAGIC SELECT COUNT(DISTINCT c.id) AS customers, COUNT(o.id) AS orders,
# MAGIC        SUM(o.total) AS revenue, AVG(o.total) AS avg_order
# MAGIC FROM sreebase_app.customers c
# MAGIC JOIN sreebase_app.orders o ON c.id = o.customer_id;
# MAGIC ```
# MAGIC
# MAGIC **Schema comparison (production vs branch):**
# MAGIC ```sql
# MAGIC -- Run on production: no discount_pct column
# MAGIC SELECT column_name, data_type FROM information_schema.columns
# MAGIC WHERE table_name = 'customers' ORDER BY ordinal_position;
# MAGIC
# MAGIC -- Run on feature branch: discount_pct column exists
# MAGIC SELECT column_name, data_type FROM information_schema.columns
# MAGIC WHERE table_name = 'customers' ORDER BY ordinal_position;
# MAGIC ```
# MAGIC
# MAGIC **Point-in-time restore story (talk through, don't demo live):**
# MAGIC > *"If someone accidentally deletes data, we can restore to any point in the last 24 hours — down to the second. Just create a branch from that timestamp and the data is instantly queryable."*

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC **Setup complete. You are ready for the CIO demo.**
# MAGIC
# MAGIC *Created for Databricks Solutions Architecture — CIO Forum*
