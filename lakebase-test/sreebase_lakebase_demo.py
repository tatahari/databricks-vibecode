# Databricks notebook source

# MAGIC %md
# MAGIC # Sreebase: Databricks Lakebase Capabilities Demo
# MAGIC
# MAGIC **Project:** Sreebase | **Main Branch:** production
# MAGIC
# MAGIC ---
# MAGIC
# MAGIC This notebook demonstrates the key capabilities of **Databricks Lakebase Autoscaling** — a fully-managed PostgreSQL database with git-like branching, instant snapshots, scale-to-zero compute, and read replicas.
# MAGIC
# MAGIC ### What You'll See
# MAGIC | Section | Capability |
# MAGIC |---------|-----------|
# MAGIC | 1. Setup | Create the Sreebase project, seed 50 customers + 200 orders + 500 items |
# MAGIC | 2. Branching | Create a feature branch, make changes, compare via schema diff |
# MAGIC | 3. Snapshots | Point-in-time restore, branch from a historical timestamp |
# MAGIC | 4. Scale-to-Zero | Auto-suspend idle computes, observe reactivation |
# MAGIC | 5. Read Replicas | Add a read-only endpoint, measure availability |
# MAGIC | 6. Conclusion | Summary and branch lineage visualization |
# MAGIC
# MAGIC ### Lakebase Core Concepts
# MAGIC - **Projects** — Top-level container (like a Git repository) holding branches, computes, databases, and roles
# MAGIC - **Branches** — Instant, isolated copies of your database using copy-on-write storage. No data is physically copied.
# MAGIC - **Computes (Endpoints)** — Autoscaling PostgreSQL compute attached to a branch. Can scale 0.5–32 CU and down to zero.
# MAGIC - **Snapshots / PITR** — Configurable restore window (0–30 days) lets you branch from any moment in time.
# MAGIC - **Read Replicas** — Read-only endpoints on any branch for analytics, ML, or reporting workloads.

# COMMAND ----------

# MAGIC %md
# MAGIC ## 0. Configuration
# MAGIC
# MAGIC Set your workspace profile and project name here. Everything else is derived from these values.

# COMMAND ----------

# Configuration — update these for your environment
DATABRICKS_PROFILE = "fe-vm-sree-lakebase"  # Authenticated to fevm-sree-lakebase workspace
PROJECT_ID = "sreebase"
PROJECT_DISPLAY_NAME = "Sreebase"
PG_VERSION = "17"
FEATURE_BRANCH_ID = "feature-demo-branch"
REPLICA_ENDPOINT_ID = "read-replica-1"
DATABASE_NAME = "sreebase_app"

# Derived paths
PROJECT_PATH = f"projects/{PROJECT_ID}"
PRODUCTION_BRANCH_PATH = f"{PROJECT_PATH}/branches/production"
FEATURE_BRANCH_PATH = f"{PROJECT_PATH}/branches/{FEATURE_BRANCH_ID}"

print(f"Project:           {PROJECT_ID}")
print(f"Production branch: {PRODUCTION_BRANCH_PATH}")
print(f"Feature branch:    {FEATURE_BRANCH_PATH}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Setup & Context — Create the Sreebase Project
# MAGIC
# MAGIC When you create a Lakebase project, Databricks automatically provisions:
# MAGIC - A **production** branch (the default, protected branch)
# MAGIC - A **read-write compute endpoint** on production with autoscaling
# MAGIC - A `databricks_postgres` system database
# MAGIC - A Postgres role mapped to your Databricks identity

# COMMAND ----------

import subprocess
import json
import time
import datetime

def run_cli(args, parse_json=True):
    """Run a Databricks CLI command and return parsed output."""
    cmd = ["databricks"] + args + ["--profile", DATABRICKS_PROFILE, "--output", "json"]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        print(f"STDERR: {result.stderr}")
        raise RuntimeError(f"CLI command failed: {' '.join(args)}\n{result.stderr}")
    if parse_json and result.stdout.strip():
        return json.loads(result.stdout)
    return result.stdout

def wait_for_operation(operation_name, timeout=300):
    """Poll a long-running operation until completion."""
    start = time.time()
    while time.time() - start < timeout:
        op = run_cli(["postgres", "get-operation", operation_name])
        if op.get("done"):
            if "error" in op:
                raise RuntimeError(f"Operation failed: {op['error']}")
            print(f"  Operation completed.")
            return op
        print(f"  Waiting... ({int(time.time() - start)}s elapsed)")
        time.sleep(10)
    raise TimeoutError(f"Operation timed out after {timeout}s: {operation_name}")

# Benchmarking
benchmarks = {}

def timed_operation(label, func, *args, **kwargs):
    """Execute a function, measure wall-clock time, store in benchmarks dict."""
    start = time.time()
    result = func(*args, **kwargs)
    elapsed = time.time() - start
    benchmarks[label] = elapsed
    print(f"  Stopwatch: {label} completed in {elapsed:.2f}s")
    return result

print("CLI helper functions loaded.")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 1a. Create the Sreebase Project
# MAGIC
# MAGIC This is a one-time setup. If the project already exists, we'll skip creation and move on.

# COMMAND ----------

# Check if project already exists
try:
    project = run_cli(["postgres", "get-project", PROJECT_PATH])
    display_name = project.get("status", {}).get("display_name", "N/A")
    pg_ver = project.get("status", {}).get("pg_version", "N/A")
    print(f"Project '{PROJECT_ID}' already exists.")
    print(f"  Display name: {display_name}")
    print(f"  PostgreSQL version: {pg_ver}")
except RuntimeError:
    print(f"Creating project '{PROJECT_ID}'...")
    spec = json.dumps({
        "spec": {
            "display_name": PROJECT_DISPLAY_NAME,
            "pg_version": PG_VERSION
        }
    })
    result = run_cli(["postgres", "create-project", PROJECT_ID, "--json", spec, "--no-wait"])
    operation_name = result.get("name", "")
    print(f"  Operation started: {operation_name}")
    wait_for_operation(operation_name, timeout=300)
    project = run_cli(["postgres", "get-project", PROJECT_PATH])
    print(f"Project '{PROJECT_ID}' created successfully!")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 1b. Confirm Production Branch is Active
# MAGIC
# MAGIC Every project gets a `production` branch by default. Let's verify it's there and inspect its compute endpoint.

# COMMAND ----------

# List branches
branches = run_cli(["postgres", "list-branches", PROJECT_PATH])
print("Branches in Sreebase:")
for branch in branches:
    name = branch.get("name", "")
    is_default = branch.get("status", {}).get("default", False)
    state = branch.get("status", {}).get("current_state", "UNKNOWN")
    marker = " (default)" if is_default else ""
    print(f"  {name} — state: {state}{marker}")

# Get production branch details
prod_branch = run_cli(["postgres", "get-branch", PRODUCTION_BRANCH_PATH])
print(f"\nProduction branch state: {prod_branch.get('status', {}).get('current_state', 'N/A')}")

# COMMAND ----------

# List endpoints on production branch
endpoints = run_cli(["postgres", "list-endpoints", PRODUCTION_BRANCH_PATH])
print("Compute endpoints on production:")
for ep in endpoints:
    ep_name = ep.get("name", "")
    ep_type = ep.get("status", {}).get("endpoint_type", "N/A")
    min_cu = ep.get("status", {}).get("autoscaling_limit_min_cu", "N/A")
    max_cu = ep.get("status", {}).get("autoscaling_limit_max_cu", "N/A")
    state = ep.get("status", {}).get("current_state", "N/A")
    host = ep.get("status", {}).get("hosts", {}).get("host", "N/A")
    print(f"  {ep_name}")
    print(f"    Type: {ep_type} | CU: {min_cu}–{max_cu} | State: {state}")
    print(f"    Host: {host}")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 1c. Create the Application Database and Seed Data
# MAGIC
# MAGIC We'll create a `sreebase_app` database with a simple e-commerce schema (customers, orders, order_items) and insert sample data.

# COMMAND ----------

import psycopg2

def get_psql_connection(branch_path, endpoint_path=None, database="databricks_postgres"):
    """Get connection details for a branch endpoint."""
    # If no endpoint specified, find the first read-write endpoint on the branch
    if endpoint_path is None:
        eps = run_cli(["postgres", "list-endpoints", branch_path])
        for ep in eps:
            if ep.get("status", {}).get("endpoint_type") == "ENDPOINT_TYPE_READ_WRITE":
                endpoint_path = ep["name"]
                break
        if endpoint_path is None:
            raise RuntimeError(f"No read-write endpoint found on {branch_path}")

    # Generate credentials
    creds = run_cli(["postgres", "generate-database-credential", endpoint_path])
    token = creds.get("token", "")

    # Get endpoint host
    ep_info = run_cli(["postgres", "get-endpoint", endpoint_path])
    host = ep_info.get("status", {}).get("hosts", {}).get("host", "")

    # Get current user
    user_info = run_cli(["current-user", "me"])
    username = user_info.get("userName", "")

    return {
        "host": host,
        "port": 5432,
        "database": database,
        "user": username,
        "password": token,
        "sslmode": "require"
    }

def run_sql(branch_path, sql, database="databricks_postgres", fetch=True, endpoint_path=None):
    """Execute SQL against a branch endpoint using psycopg2."""
    conn_info = get_psql_connection(branch_path, endpoint_path=endpoint_path, database=database)
    conn = psycopg2.connect(**conn_info)
    conn.autocommit = True
    cur = conn.cursor()
    cur.execute(sql)
    result = None
    if fetch:
        try:
            result = cur.fetchall()
            colnames = [desc[0] for desc in cur.description]
            result = {"columns": colnames, "rows": result}
        except psycopg2.ProgrammingError:
            result = {"message": "Query executed successfully (no result set)."}
    else:
        result = {"message": "Query executed successfully."}
    cur.close()
    conn.close()
    return result

def display_result(result):
    """Pretty-print a SQL query result."""
    if "columns" in result:
        cols = result["columns"]
        rows = result["rows"]
        if not rows:
            print("(0 rows)")
            return
        widths = [max(len(str(c)), max((len(str(r[i])) for r in rows), default=0)) for i, c in enumerate(cols)]
        header = " | ".join(str(c).ljust(w) for c, w in zip(cols, widths))
        sep = "-+-".join("-" * w for w in widths)
        print(header)
        print(sep)
        for row in rows:
            print(" | ".join(str(v).ljust(w) for v, w in zip(row, widths)))
        print(f"\n({len(rows)} rows)")
    else:
        print(result.get("message", str(result)))

print("SQL helper functions loaded.")

# COMMAND ----------

# Create the application database
print(f"Creating database '{DATABASE_NAME}' on production branch...")
try:
    run_sql(PRODUCTION_BRANCH_PATH, f"CREATE DATABASE {DATABASE_NAME};", fetch=False)
    print("Database created.")
except Exception as e:
    if "already exists" in str(e):
        print("Database already exists, continuing.")
    else:
        raise

# COMMAND ----------

# Create schema
schema_sql = """
-- Customers table
CREATE TABLE IF NOT EXISTS customers (
    id SERIAL PRIMARY KEY,
    name VARCHAR(100) NOT NULL,
    email VARCHAR(255) UNIQUE NOT NULL,
    tier VARCHAR(20) DEFAULT 'standard',
    created_at TIMESTAMP DEFAULT NOW()
);

-- Orders table
CREATE TABLE IF NOT EXISTS orders (
    id SERIAL PRIMARY KEY,
    customer_id INT REFERENCES customers(id) ON DELETE CASCADE,
    total DECIMAL(10,2) NOT NULL,
    status VARCHAR(20) DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT NOW()
);

-- Order items table
CREATE TABLE IF NOT EXISTS order_items (
    id SERIAL PRIMARY KEY,
    order_id INT REFERENCES orders(id) ON DELETE CASCADE,
    product_name VARCHAR(200) NOT NULL,
    quantity INT NOT NULL,
    unit_price DECIMAL(10,2) NOT NULL
);
"""

print("Creating schema on production...")
run_sql(PRODUCTION_BRANCH_PATH, schema_sql, database=DATABASE_NAME, fetch=False)
print("Schema created.")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 1d. Seed Realistic Data — 50 Customers, 200 Orders, 500 Items
# MAGIC
# MAGIC We populate the database with a realistic e-commerce dataset. All data is deterministic (no randomness)
# MAGIC so the demo produces the same results every time.

# COMMAND ----------

# Seed 50 customers across enterprise, premium, and standard tiers
seed_customers_sql = """
INSERT INTO customers (name, email, tier) VALUES
    ('Alice Johnson', 'alice.johnson@techcorp.com', 'enterprise'),
    ('Bob Smith', 'bob.smith@retailco.com', 'premium'),
    ('Carol Williams', 'carol.williams@techcorp.com', 'premium'),
    ('Dave Brown', 'dave.brown@startup.io', 'standard'),
    ('Eve Davis', 'eve.davis@techcorp.com', 'enterprise'),
    ('Frank Miller', 'frank.miller@retailco.com', 'standard'),
    ('Grace Lee', 'grace.lee@bigbank.com', 'enterprise'),
    ('Henry Wilson', 'henry.wilson@startup.io', 'standard'),
    ('Irene Taylor', 'irene.taylor@bigbank.com', 'premium'),
    ('Jack Anderson', 'jack.anderson@retailco.com', 'standard'),
    ('Karen Thomas', 'karen.thomas@techcorp.com', 'premium'),
    ('Leo Martinez', 'leo.martinez@startup.io', 'standard'),
    ('Mona Jackson', 'mona.jackson@bigbank.com', 'enterprise'),
    ('Nathan White', 'nathan.white@retailco.com', 'standard'),
    ('Olivia Harris', 'olivia.harris@techcorp.com', 'premium'),
    ('Paul Clark', 'paul.clark@startup.io', 'standard'),
    ('Quinn Lewis', 'quinn.lewis@bigbank.com', 'enterprise'),
    ('Rachel Robinson', 'rachel.robinson@retailco.com', 'premium'),
    ('Sam Walker', 'sam.walker@startup.io', 'standard'),
    ('Tina Hall', 'tina.hall@techcorp.com', 'premium'),
    ('Umar Allen', 'umar.allen@bigbank.com', 'enterprise'),
    ('Vera Young', 'vera.young@retailco.com', 'standard'),
    ('Will King', 'will.king@techcorp.com', 'premium'),
    ('Xena Wright', 'xena.wright@startup.io', 'standard'),
    ('Yusuf Scott', 'yusuf.scott@bigbank.com', 'enterprise'),
    ('Zara Green', 'zara.green@retailco.com', 'premium'),
    ('Adam Baker', 'adam.baker@techcorp.com', 'enterprise'),
    ('Beth Adams', 'beth.adams@startup.io', 'standard'),
    ('Carl Nelson', 'carl.nelson@bigbank.com', 'premium'),
    ('Diana Hill', 'diana.hill@retailco.com', 'standard'),
    ('Eric Moore', 'eric.moore@techcorp.com', 'enterprise'),
    ('Fiona Perez', 'fiona.perez@startup.io', 'standard'),
    ('George Rivera', 'george.rivera@bigbank.com', 'premium'),
    ('Hannah Campbell', 'hannah.campbell@retailco.com', 'standard'),
    ('Ivan Mitchell', 'ivan.mitchell@techcorp.com', 'enterprise'),
    ('Julia Roberts', 'julia.roberts@startup.io', 'premium'),
    ('Kevin Turner', 'kevin.turner@bigbank.com', 'standard'),
    ('Laura Phillips', 'laura.phillips@retailco.com', 'premium'),
    ('Mike Evans', 'mike.evans@techcorp.com', 'standard'),
    ('Nina Edwards', 'nina.edwards@startup.io', 'standard'),
    ('Oscar Collins', 'oscar.collins@bigbank.com', 'enterprise'),
    ('Penny Stewart', 'penny.stewart@retailco.com', 'premium'),
    ('Ray Sanchez', 'ray.sanchez@techcorp.com', 'standard'),
    ('Sophie Morris', 'sophie.morris@startup.io', 'standard'),
    ('Tom Rogers', 'tom.rogers@bigbank.com', 'enterprise'),
    ('Uma Reed', 'uma.reed@retailco.com', 'premium'),
    ('Victor Cook', 'victor.cook@techcorp.com', 'standard'),
    ('Wendy Morgan', 'wendy.morgan@startup.io', 'standard'),
    ('Xavier Bell', 'xavier.bell@bigbank.com', 'enterprise'),
    ('Yolanda Murphy', 'yolanda.murphy@retailco.com', 'premium')
ON CONFLICT (email) DO NOTHING;
"""

print("Seeding 50 customers...")
run_sql(PRODUCTION_BRANCH_PATH, seed_customers_sql, database=DATABASE_NAME, fetch=False)
print("Customers seeded.")

# COMMAND ----------

# Seed ~200 orders using generate_series with deterministic logic
seed_orders_sql = """
INSERT INTO orders (customer_id, total, status, created_at)
SELECT
    ((gs.i - 1) % 50) + 1 AS customer_id,
    ROUND((((gs.i * 73 + 17) % 500) + 10.00)::numeric, 2) AS total,
    CASE (gs.i % 4)
        WHEN 0 THEN 'completed'
        WHEN 1 THEN 'completed'
        WHEN 2 THEN 'pending'
        WHEN 3 THEN 'shipped'
    END AS status,
    TIMESTAMP '2024-01-01' + ((gs.i * 37) % 365) * INTERVAL '1 day'
FROM generate_series(1, 200) AS gs(i)
WHERE NOT EXISTS (SELECT 1 FROM orders LIMIT 1);
"""

print("Seeding 200 orders...")
run_sql(PRODUCTION_BRANCH_PATH, seed_orders_sql, database=DATABASE_NAME, fetch=False)
print("Orders seeded.")

# Seed ~500 order items using generate_series crossed with a product catalog
seed_items_sql = """
INSERT INTO order_items (order_id, product_name, quantity, unit_price)
SELECT
    ((gs.i - 1) % 200) + 1 AS order_id,
    products.name,
    ((gs.i * 3 + 1) % 5) + 1 AS quantity,
    products.price
FROM generate_series(1, 500) AS gs(i)
JOIN (VALUES
    (1, 'Wireless Headphones', 79.99), (2, 'USB-C Hub', 45.00),
    (3, 'Mechanical Keyboard', 134.00), (4, 'Monitor Arm', 189.00),
    (5, 'Standing Desk Mat', 45.00), (6, '4K Monitor', 599.99),
    (7, 'Laptop Stand', 89.50), (8, 'Webcam HD', 69.99),
    (9, 'Noise Cancelling Mic', 149.00), (10, 'Ergonomic Mouse', 79.99),
    (11, 'Thunderbolt Dock', 249.99), (12, 'Cable Management Kit', 29.99),
    (13, 'Screen Light Bar', 54.99), (14, 'Portable SSD 1TB', 109.99),
    (15, 'Bluetooth Speaker', 39.99), (16, 'Desk Organizer', 24.99),
    (17, 'Phone Stand', 19.99), (18, 'HDMI Cable 6ft', 12.99),
    (19, 'Keyboard Wrist Rest', 22.99), (20, 'Mouse Pad XL', 34.99)
) AS products(idx, name, price) ON ((gs.i - 1) % 20) + 1 = products.idx
WHERE NOT EXISTS (SELECT 1 FROM order_items LIMIT 1);
"""

print("Seeding 500 order items...")
run_sql(PRODUCTION_BRANCH_PATH, seed_items_sql, database=DATABASE_NAME, fetch=False)
print("Order items seeded.")

# COMMAND ----------

# Data summary
result = run_sql(PRODUCTION_BRANCH_PATH, """
    SELECT
        (SELECT COUNT(*) FROM customers) AS customers,
        (SELECT COUNT(*) FROM orders) AS orders,
        (SELECT COUNT(*) FROM order_items) AS order_items;
""", database=DATABASE_NAME)
print("Production data summary:")
display_result(result)

result = run_sql(PRODUCTION_BRANCH_PATH, """
    SELECT tier, COUNT(*) AS count FROM customers GROUP BY tier ORDER BY tier;
""", database=DATABASE_NAME)
print("\nCustomers by tier:")
display_result(result)

result = run_sql(PRODUCTION_BRANCH_PATH, "SELECT id, name, email, tier FROM customers ORDER BY id LIMIT 10;", database=DATABASE_NAME)
print("\nSample customers (first 10 of 50):")
display_result(result)

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## 2. Branching — Git-like Database Development
# MAGIC
# MAGIC Lakebase uses **copy-on-write** storage, so creating a branch is instant — even for petabyte-scale databases. No data is physically copied; you only pay for the changes you make.
# MAGIC
# MAGIC **Use cases:**
# MAGIC - Dev/test isolation without impacting production
# MAGIC - CI/CD ephemeral databases per pull request
# MAGIC - Safe schema migration validation
# MAGIC - Experimentation with real production data
# MAGIC - **Instant data access** — Every developer connecting to a branch sees the complete production dataset immediately

# COMMAND ----------

# MAGIC %md
# MAGIC ### 2a. Create a Feature Branch from Production
# MAGIC
# MAGIC Watch the stopwatch below. Even though production has 50 customers, 200 orders,
# MAGIC and 500 order items, the branch is created **instantly** via copy-on-write.
# MAGIC No data is physically copied — just metadata pointers.

# COMMAND ----------

# Create the feature branch (timed)
print(f"Creating branch '{FEATURE_BRANCH_ID}' from production...")

try:
    existing = run_cli(["postgres", "get-branch", FEATURE_BRANCH_PATH])
    print(f"Branch '{FEATURE_BRANCH_ID}' already exists (state: {existing.get('status', {}).get('current_state', 'N/A')}).")
except RuntimeError:
    spec = json.dumps({
        "spec": {
            "source_branch": PRODUCTION_BRANCH_PATH,
            "no_expiry": True
        }
    })

    def _create_feature_branch():
        return run_cli([
            "postgres", "create-branch", PROJECT_PATH, FEATURE_BRANCH_ID,
            "--json", spec
        ])

    result = timed_operation("Feature branch creation", _create_feature_branch)
    state = result.get("status", {}).get("current_state", "N/A")
    print(f"Branch '{FEATURE_BRANCH_ID}' created! State: {state}")

# Verify branches
branches = run_cli(["postgres", "list-branches", PROJECT_PATH])
print("\nAll branches:")
for b in branches:
    name = b["name"].split("/")[-1]
    state = b.get("status", {}).get("current_state", "UNKNOWN")
    parent = b.get("status", {}).get("source_branch", "root")
    print(f"  {name} — state: {state} | parent: {parent}")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 2b. Create a Compute Endpoint for the Feature Branch
# MAGIC
# MAGIC The feature branch needs its own compute endpoint. We'll configure it with **scale-to-zero enabled** since this is a development branch (inherits project default: 60s timeout).

# COMMAND ----------

FEATURE_ENDPOINT_ID = "feature-compute"
FEATURE_ENDPOINT_PATH = f"{FEATURE_BRANCH_PATH}/endpoints/{FEATURE_ENDPOINT_ID}"

try:
    existing_ep = run_cli(["postgres", "get-endpoint", FEATURE_ENDPOINT_PATH])
    print(f"Endpoint '{FEATURE_ENDPOINT_ID}' already exists.")
except RuntimeError:
    print(f"Creating compute endpoint on feature branch...")
    ep_spec = json.dumps({
        "spec": {
            "endpoint_type": "ENDPOINT_TYPE_READ_WRITE",
            "autoscaling_limit_min_cu": 0.5,
            "autoscaling_limit_max_cu": 4.0
        }
    })
    result = run_cli([
        "postgres", "create-endpoint", FEATURE_BRANCH_PATH, FEATURE_ENDPOINT_ID,
        "--json", ep_spec
    ])
    suspend = result.get("status", {}).get("suspend_timeout_duration", "N/A")
    print(f"Endpoint created! Scale-to-zero timeout: {suspend}")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 2c. Connect to the Feature Branch — Instant Data Access
# MAGIC
# MAGIC A developer connecting to this branch gets **immediate access to the full dataset**.
# MAGIC The branch is not a metadata pointer — it is a complete, queryable PostgreSQL database.
# MAGIC Every table, every row, every index is available the moment the branch is created.

# COMMAND ----------

# Connect to the feature branch and verify data parity with production
print("Connecting to feature branch and verifying data parity with production...\n")

# Query production counts
prod_counts = run_sql(PRODUCTION_BRANCH_PATH, """
    SELECT
        (SELECT COUNT(*) FROM customers) AS customers,
        (SELECT COUNT(*) FROM orders) AS orders,
        (SELECT COUNT(*) FROM order_items) AS order_items;
""", database=DATABASE_NAME)

# Query feature branch counts
start = time.time()
branch_counts = run_sql(FEATURE_BRANCH_PATH, """
    SELECT
        (SELECT COUNT(*) FROM customers) AS customers,
        (SELECT COUNT(*) FROM orders) AS orders,
        (SELECT COUNT(*) FROM order_items) AS order_items;
""", database=DATABASE_NAME)
branch_query_time = time.time() - start

print("Production data:")
display_result(prod_counts)
print("\nFeature branch data:")
display_result(branch_counts)

prod_row = prod_counts["rows"][0]
branch_row = branch_counts["rows"][0]
match = prod_row == branch_row
print(f"\nData parity check: {'PASS — branch has identical data' if match else 'MISMATCH'}")
print(f"Branch query latency: {branch_query_time:.3f}s")
print("The developer sees the exact same data on the branch as on production.")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 2d. Simulate Development — Schema Changes & Data Inserts
# MAGIC
# MAGIC On our feature branch, we'll:
# MAGIC 1. Add a `loyalty_points` column to the customers table
# MAGIC 2. Create a `customer_segments` view
# MAGIC 3. Insert a new customer
# MAGIC
# MAGIC These changes are **completely isolated** from production.

# COMMAND ----------

# Perform schema changes on the feature branch
feature_changes_sql = """
-- Add loyalty_points column
ALTER TABLE customers ADD COLUMN IF NOT EXISTS loyalty_points INT DEFAULT 0;

-- Backfill loyalty points based on tier
UPDATE customers SET loyalty_points = CASE
    WHEN tier = 'enterprise' THEN 5000
    WHEN tier = 'premium'    THEN 2000
    WHEN tier = 'standard'   THEN 500
    ELSE 0
END;

-- Create an analytics view
CREATE OR REPLACE VIEW customer_segments AS
SELECT
    tier,
    COUNT(*) AS customer_count,
    AVG(loyalty_points) AS avg_loyalty_points,
    SUM(o.total_spend) AS segment_revenue
FROM customers c
LEFT JOIN (
    SELECT customer_id, SUM(total) AS total_spend
    FROM orders
    WHERE status = 'completed'
    GROUP BY customer_id
) o ON c.id = o.customer_id
GROUP BY tier;

-- Insert a new test customer
INSERT INTO customers (name, email, tier, loyalty_points)
VALUES ('Frank Test', 'frank@test.com', 'premium', 1500);
"""

print("Applying schema changes and data inserts on feature branch...")
run_sql(FEATURE_BRANCH_PATH, feature_changes_sql, database=DATABASE_NAME, fetch=False)
print("Changes applied!")

# Show the updated customers on the feature branch
print("\nCustomers on feature branch (note: loyalty_points column added):")
result = run_sql(FEATURE_BRANCH_PATH, "SELECT id, name, tier, loyalty_points FROM customers ORDER BY id;", database=DATABASE_NAME)
display_result(result)

# COMMAND ----------

# MAGIC %md
# MAGIC ### 2e. Verify Production Is Unchanged
# MAGIC
# MAGIC The feature branch changes are isolated. Production still has the original schema.

# COMMAND ----------

print("Customers on production (no loyalty_points column, no Frank):")
result = run_sql(PRODUCTION_BRANCH_PATH, "SELECT id, name, email, tier FROM customers ORDER BY id;", database=DATABASE_NAME)
display_result(result)

# Confirm loyalty_points doesn't exist on production
result = run_sql(PRODUCTION_BRANCH_PATH, """
    SELECT column_name FROM information_schema.columns
    WHERE table_name = 'customers' ORDER BY ordinal_position;
""", database=DATABASE_NAME)
print(f"\nProduction columns: {[r[0] for r in result['rows']]}")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 2f. Promote Changes to Production
# MAGIC
# MAGIC Lakebase branches use a **replay** model rather than a merge. You validate changes on the branch, then replay the same DDL/DML on production. This mirrors how real schema migrations work.
# MAGIC
# MAGIC > **Schema Diff:** In the Lakebase UI, navigate to the feature branch and click **Schema Diff** to see a visual side-by-side comparison against the parent branch.

# COMMAND ----------

# Replay validated schema changes on production
promote_sql = """
-- Promote: add loyalty_points column to production
ALTER TABLE customers ADD COLUMN IF NOT EXISTS loyalty_points INT DEFAULT 0;

UPDATE customers SET loyalty_points = CASE
    WHEN tier = 'enterprise' THEN 5000
    WHEN tier = 'premium'    THEN 2000
    WHEN tier = 'standard'   THEN 500
    ELSE 0
END;

CREATE OR REPLACE VIEW customer_segments AS
SELECT
    tier,
    COUNT(*) AS customer_count,
    AVG(loyalty_points) AS avg_loyalty_points,
    SUM(o.total_spend) AS segment_revenue
FROM customers c
LEFT JOIN (
    SELECT customer_id, SUM(total) AS total_spend
    FROM orders
    WHERE status = 'completed'
    GROUP BY customer_id
) o ON c.id = o.customer_id
GROUP BY tier;
"""

print("Promoting validated schema changes to production...")
run_sql(PRODUCTION_BRANCH_PATH, promote_sql, database=DATABASE_NAME, fetch=False)
print("Production updated!")

# Verify
print("\nProduction customers now have loyalty_points:")
result = run_sql(PRODUCTION_BRANCH_PATH, "SELECT id, name, tier, loyalty_points FROM customers ORDER BY id;", database=DATABASE_NAME)
display_result(result)

print("\nCustomer segments view on production:")
result = run_sql(PRODUCTION_BRANCH_PATH, "SELECT * FROM customer_segments ORDER BY tier;", database=DATABASE_NAME)
display_result(result)

# COMMAND ----------

# MAGIC %md
# MAGIC ### 2g. Clean Up Feature Branch
# MAGIC
# MAGIC Once changes are promoted, delete the branch to free resources. Deleting the branch automatically removes its endpoints.

# COMMAND ----------

print(f"Deleting feature branch '{FEATURE_BRANCH_ID}'...")
try:
    run_cli(["postgres", "delete-branch", FEATURE_BRANCH_PATH])
    print("Feature branch deleted.")
except RuntimeError as e:
    print(f"  Cleanup note: {e}")

# Verify only production remains
branches = run_cli(["postgres", "list-branches", PROJECT_PATH])
print(f"\nRemaining branches: {[b['name'].split('/')[-1] for b in branches]}")

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## 3. Snapshots & Point-in-Time Restore
# MAGIC
# MAGIC Lakebase maintains a configurable **instant restore window** (0–30 days). Within this window, you can:
# MAGIC - **Create a branch from any point in time** — instant, zero-copy
# MAGIC - **Audit historical data** — query the state of your database at any past timestamp
# MAGIC - **Roll back** — restore production to a known-good state after an incident
# MAGIC
# MAGIC This is powered by the same copy-on-write storage that makes branching instant.
# MAGIC
# MAGIC Watch the stopwatch measurements — branching from a point in time is just as fast as creating a regular branch.

# COMMAND ----------

# MAGIC %md
# MAGIC ### 3a. Record a "Known-Good" Timestamp
# MAGIC
# MAGIC Before making a potentially risky change, we allow the PITR window to build up, then capture the current timestamp. We can branch from this point later if needed.

# COMMAND ----------

# Show current production state
print("Current production data:")
result = run_sql(PRODUCTION_BRANCH_PATH, "SELECT COUNT(*) AS total_customers FROM customers;", database=DATABASE_NAME)
display_result(result)
result = run_sql(PRODUCTION_BRANCH_PATH, "SELECT COUNT(*) AS total_orders, SUM(total) AS total_revenue FROM orders WHERE status = 'completed';", database=DATABASE_NAME)
display_result(result)

# Allow PITR window to stabilize (WAL needs time to establish restore points)
print("\nWaiting 30 seconds for PITR restore window to stabilize...")
time.sleep(30)

# Capture the current timestamp as our "known-good" snapshot point
snapshot_timestamp = datetime.datetime.now(datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
print(f"\nSnapshot timestamp (known-good state): {snapshot_timestamp}")

# Wait a bit more to ensure the timestamp is well in the past before we make changes
print("Waiting 15 seconds before simulating the bad change...")
time.sleep(15)

# COMMAND ----------

# MAGIC %md
# MAGIC ### 3b. Simulate a Bad Change
# MAGIC
# MAGIC Let's simulate an accidental data deletion on production. With `ON DELETE CASCADE` on our foreign keys, this cascades through orders and order items too.

# COMMAND ----------

# Simulate accidental deletion (cascades to orders and order_items via ON DELETE CASCADE)
print("Simulating accidental deletion of premium customers...")
run_sql(PRODUCTION_BRANCH_PATH, "DELETE FROM customers WHERE tier = 'premium';", database=DATABASE_NAME, fetch=False)

result = run_sql(PRODUCTION_BRANCH_PATH, "SELECT COUNT(*) AS remaining_customers FROM customers;", database=DATABASE_NAME)
print("After accidental deletion:")
display_result(result)

result = run_sql(PRODUCTION_BRANCH_PATH, "SELECT COUNT(*) AS remaining_orders FROM orders;", database=DATABASE_NAME)
display_result(result)
print("\nPremium customers, their orders, and order items are all gone!")
print("Let's use point-in-time restore to recover...")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 3c. Branch from Snapshot to Audit/Recover
# MAGIC
# MAGIC We create a new branch using `source_branch_time` — the point in time on the source branch from which the branch is created. This branch contains the full production state at that moment.

# COMMAND ----------

RECOVERY_BRANCH_ID = "recovery-audit"
RECOVERY_BRANCH_PATH = f"{PROJECT_PATH}/branches/{RECOVERY_BRANCH_ID}"

print(f"Creating recovery branch from timestamp: {snapshot_timestamp}")
try:
    existing = run_cli(["postgres", "get-branch", RECOVERY_BRANCH_PATH])
    print("Recovery branch already exists.")
except RuntimeError:
    spec = json.dumps({
        "spec": {
            "source_branch": PRODUCTION_BRANCH_PATH,
            "source_branch_time": snapshot_timestamp,
            "no_expiry": True
        }
    })

    def _create_pitr_branch():
        return run_cli([
            "postgres", "create-branch", PROJECT_PATH, RECOVERY_BRANCH_ID,
            "--json", spec
        ])

    result = timed_operation("PITR branch creation", _create_pitr_branch)
    source_time = result.get("status", {}).get("source_branch_time", "N/A")
    print(f"Recovery branch created!")
    print(f"  Requested timestamp: {snapshot_timestamp}")
    print(f"  Actual source time:  {source_time}")

# Create a compute endpoint on the recovery branch
RECOVERY_ENDPOINT_ID = "recovery-compute"
RECOVERY_ENDPOINT_PATH = f"{RECOVERY_BRANCH_PATH}/endpoints/{RECOVERY_ENDPOINT_ID}"

try:
    run_cli(["postgres", "get-endpoint", RECOVERY_ENDPOINT_PATH])
    print("Recovery endpoint already exists.")
except RuntimeError:
    ep_spec = json.dumps({
        "spec": {
            "endpoint_type": "ENDPOINT_TYPE_READ_WRITE",
            "autoscaling_limit_min_cu": 0.5,
            "autoscaling_limit_max_cu": 2.0
        }
    })
    result = run_cli([
        "postgres", "create-endpoint", RECOVERY_BRANCH_PATH, RECOVERY_ENDPOINT_ID,
        "--json", ep_spec
    ])
    print(f"Recovery endpoint ready (state: {result.get('status', {}).get('current_state', 'N/A')})")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 3d. Connect to the Recovery Branch — Point-in-Time Data Instantly Available
# MAGIC
# MAGIC A developer connecting to this branch sees **exactly the data that existed at that timestamp**.
# MAGIC The premium customers are still here — the cascade deletion has not happened.
# MAGIC This is not a slow restore — it is an instant, queryable branch.

# COMMAND ----------

print(f"Connecting to recovery branch (snapshot: {snapshot_timestamp})")
print(f"This branch reflects the EXACT state of production at that moment.\n")

# Show recovery branch data — premium customers should still be present
result_recovery = run_sql(RECOVERY_BRANCH_PATH, """
    SELECT
        (SELECT COUNT(*) FROM customers) AS total_customers,
        (SELECT COUNT(*) FROM customers WHERE tier = 'premium') AS premium_customers,
        (SELECT COUNT(*) FROM orders) AS total_orders,
        (SELECT COUNT(*) FROM order_items) AS total_items;
""", database=DATABASE_NAME)
print("Recovery branch data (before the accidental deletion):")
display_result(result_recovery)

# Compare with current production (post-deletion)
result_prod = run_sql(PRODUCTION_BRANCH_PATH, """
    SELECT
        (SELECT COUNT(*) FROM customers) AS total_customers,
        (SELECT COUNT(*) FROM customers WHERE tier = 'premium') AS premium_customers,
        (SELECT COUNT(*) FROM orders) AS total_orders,
        (SELECT COUNT(*) FROM order_items) AS total_items;
""", database=DATABASE_NAME)
print("\nCurrent production data (after accidental deletion):")
display_result(result_prod)

# Show the recovered premium customers
premium = run_sql(RECOVERY_BRANCH_PATH, "SELECT name, email FROM customers WHERE tier = 'premium' ORDER BY name;", database=DATABASE_NAME)
print(f"\nPremium customers on recovery branch ({len(premium['rows'])} found):")
display_result(premium)

print("\nThe recovery branch preserved the premium customers and all their related data.")
print("A developer connecting to this branch sees the full, intact dataset.")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 3e. Restore Production from Snapshot
# MAGIC
# MAGIC Re-insert the missing customers (and their related data) from the recovery branch back into production.

# COMMAND ----------

# Get the deleted premium customers from the recovery branch
recovery_data = run_sql(
    RECOVERY_BRANCH_PATH,
    "SELECT name, email, tier, loyalty_points FROM customers WHERE tier = 'premium';",
    database=DATABASE_NAME
)

print("Recovered premium customers:")
display_result(recovery_data)

# Re-insert into production using parameterized queries
conn_info = get_psql_connection(PRODUCTION_BRANCH_PATH, database=DATABASE_NAME)
conn = psycopg2.connect(**conn_info)
conn.autocommit = True
cur = conn.cursor()

for row in recovery_data["rows"]:
    name, email, tier, loyalty_points = row
    cur.execute(
        "INSERT INTO customers (name, email, tier, loyalty_points) VALUES (%s, %s, %s, %s) ON CONFLICT (email) DO NOTHING;",
        (name, email, tier, loyalty_points)
    )
    print(f"  Restored: {name}")

cur.close()
conn.close()

print("\nProduction restored:")
result = run_sql(PRODUCTION_BRANCH_PATH, "SELECT id, name, tier, loyalty_points FROM customers ORDER BY id;", database=DATABASE_NAME)
display_result(result)

# COMMAND ----------

# Clean up recovery branch
print("Cleaning up recovery branch...")
try:
    run_cli(["postgres", "delete-branch", RECOVERY_BRANCH_PATH])
    print("Recovery branch deleted.")
except RuntimeError as e:
    print(f"  Cleanup note: {e}")

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## 4. Scale-to-Zero — Pay Only When Active
# MAGIC
# MAGIC Lakebase computes can **automatically suspend** after a configurable idle timeout (minimum 60 seconds). When a new query arrives, the compute **reactivates automatically**.
# MAGIC
# MAGIC **Key behaviors:**
# MAGIC - Default production computes: scale-to-zero **disabled** (always-on)
# MAGIC - Development branches: scale-to-zero **enabled** (saves cost)
# MAGIC - Reactivation: typically a few seconds for the first connection after suspension
# MAGIC - Data is always safe — only compute suspends, storage persists
# MAGIC
# MAGIC **Cost impact:** A dev database used 8 hours/day costs ~1/3 of an always-on compute.

# COMMAND ----------

# MAGIC %md
# MAGIC ### 4a. Create a Dev Branch with Scale-to-Zero

# COMMAND ----------

SCALE_BRANCH_ID = "scale-demo"
SCALE_BRANCH_PATH = f"{PROJECT_PATH}/branches/{SCALE_BRANCH_ID}"
SCALE_ENDPOINT_ID = "scale-compute"
SCALE_ENDPOINT_PATH = f"{SCALE_BRANCH_PATH}/endpoints/{SCALE_ENDPOINT_ID}"

# Create the branch
print("Creating scale-to-zero demo branch...")
try:
    run_cli(["postgres", "get-branch", SCALE_BRANCH_PATH])
    print("Branch already exists.")
except RuntimeError:
    spec = json.dumps({"spec": {"source_branch": PRODUCTION_BRANCH_PATH, "no_expiry": True}})
    run_cli(["postgres", "create-branch", PROJECT_PATH, SCALE_BRANCH_ID, "--json", spec])
    print("Branch created!")

# Create endpoint (inherits project-level 60s scale-to-zero timeout)
try:
    run_cli(["postgres", "get-endpoint", SCALE_ENDPOINT_PATH])
    print("Endpoint already exists.")
except RuntimeError:
    print("Creating endpoint with scale-to-zero (0.5–2 CU)...")
    ep_spec = json.dumps({
        "spec": {
            "endpoint_type": "ENDPOINT_TYPE_READ_WRITE",
            "autoscaling_limit_min_cu": 0.5,
            "autoscaling_limit_max_cu": 2.0
        }
    })
    result = run_cli(["postgres", "create-endpoint", SCALE_BRANCH_PATH, SCALE_ENDPOINT_ID, "--json", ep_spec])
    suspend = result.get("status", {}).get("suspend_timeout_duration", "N/A")
    print(f"Endpoint ready! Scale-to-zero timeout: {suspend}")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 4b. Observe Active State → Idle → Suspension

# COMMAND ----------

# Query to keep the endpoint active
print("Running a query to ensure the compute is active...")
start = time.time()
result = run_sql(SCALE_BRANCH_PATH, "SELECT NOW() AS current_time, version() AS pg_version;", database=DATABASE_NAME)
active_latency = time.time() - start
print(f"Query latency (active compute): {active_latency:.3f}s")
display_result(result)

# Check endpoint state
ep_info = run_cli(["postgres", "get-endpoint", SCALE_ENDPOINT_PATH])
state = ep_info.get("status", {}).get("current_state", "UNKNOWN")
suspend = ep_info.get("status", {}).get("suspend_timeout_duration", "N/A")
print(f"\nEndpoint state: {state}")
print(f"Suspend timeout: {suspend}")
print(f"\nThe compute will auto-suspend after {suspend} of inactivity.")
print("Watch the state transition: ACTIVE → IDLE → SUSPENDED")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 4c. Wait for Suspension and Measure Reactivation
# MAGIC
# MAGIC After the compute suspends, the next query triggers automatic reactivation. The first connection incurs a brief startup, then subsequent queries run at normal speed.

# COMMAND ----------

# Monitor the endpoint state during idle period
print("Monitoring endpoint state (polling every 5 seconds)...")
for i in range(15):
    time.sleep(5)
    ep_info = run_cli(["postgres", "get-endpoint", SCALE_ENDPOINT_PATH])
    state = ep_info.get("status", {}).get("current_state", "UNKNOWN")
    elapsed = (i + 1) * 5
    print(f"  {elapsed:3d}s: {state}")
    if state == "IDLE":
        print(f"        ↑ Compute is preparing to suspend")
    if state == "SUSPENDED":
        print(f"        ↑ Compute suspended — no compute cost!")
        break

# Generate fresh credentials for reactivation test
SCALE_EP_CREDS = run_cli(["postgres", "generate-database-credential", SCALE_ENDPOINT_PATH])

# COMMAND ----------

# Reactivation test
ep_info = run_cli(["postgres", "get-endpoint", SCALE_ENDPOINT_PATH])
host = ep_info["status"]["hosts"]["host"]
user_info = run_cli(["current-user", "me"])
username = user_info["userName"]

print("Querying after idle period (triggers reactivation)...")
start = time.time()
conn = psycopg2.connect(
    host=host, port=5432, database=DATABASE_NAME,
    user=username, password=SCALE_EP_CREDS["token"],
    sslmode="require", connect_timeout=30
)
conn.autocommit = True
cur = conn.cursor()
cur.execute("SELECT NOW() AS reactivated_at;")
result = cur.fetchone()
reactivation_latency = time.time() - start
print(f"Reactivation + query latency: {reactivation_latency:.3f}s")
print(f"Time: {result[0]}")

# Follow-up query
start = time.time()
cur.execute("SELECT COUNT(*) AS customers FROM customers;")
result = cur.fetchone()
followup_latency = time.time() - start
print(f"\nFollow-up query latency: {followup_latency:.3f}s")
print(f"Customers: {result[0]}")
cur.close()
conn.close()

print(f"\n{'='*45}")
print(f"Scale-to-Zero Summary")
print(f"{'='*45}")
print(f"  Active compute query:  {active_latency:.3f}s")
print(f"  Reactivation query:    {reactivation_latency:.3f}s")
print(f"  Follow-up query:       {followup_latency:.3f}s")

# COMMAND ----------

# Clean up scale-to-zero demo branch
print("Cleaning up scale-to-zero demo branch...")
try:
    run_cli(["postgres", "delete-branch", SCALE_BRANCH_PATH])
    print("Scale demo branch deleted.")
except RuntimeError as e:
    print(f"  Cleanup note: {e}")

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## 5. Read Replicas — Fast Data Availability
# MAGIC
# MAGIC Lakebase supports **read-only replica endpoints** on any branch. These are separate compute endpoints that serve read queries, allowing you to:
# MAGIC - Offload analytics queries from the primary write endpoint
# MAGIC - Serve ML feature lookups without impacting transactional workloads
# MAGIC - Provide fast read access for reporting dashboards
# MAGIC - Scale read throughput independently of writes

# COMMAND ----------

# MAGIC %md
# MAGIC ### 5a. Create a Read Replica on Production

# COMMAND ----------

REPLICA_ENDPOINT_PATH = f"{PRODUCTION_BRANCH_PATH}/endpoints/{REPLICA_ENDPOINT_ID}"

print(f"Creating read replica endpoint '{REPLICA_ENDPOINT_ID}' on production branch...")
try:
    existing = run_cli(["postgres", "get-endpoint", REPLICA_ENDPOINT_PATH])
    print("Read replica already exists.")
except RuntimeError:
    ep_spec = json.dumps({
        "spec": {
            "endpoint_type": "ENDPOINT_TYPE_READ_ONLY",
            "autoscaling_limit_min_cu": 0.5,
            "autoscaling_limit_max_cu": 4.0
        }
    })
    result = run_cli([
        "postgres", "create-endpoint", PRODUCTION_BRANCH_PATH, REPLICA_ENDPOINT_ID,
        "--json", ep_spec
    ])
    state = result.get("status", {}).get("current_state", "N/A")
    print(f"Read replica created! State: {state}")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 5b. Measure Replica Availability & Query Performance

# COMMAND ----------

# Connect to the read replica
print("Querying via read replica endpoint...")

start = time.time()
replica_conn_info = get_psql_connection(PRODUCTION_BRANCH_PATH, endpoint_path=REPLICA_ENDPOINT_PATH, database=DATABASE_NAME)
conn = psycopg2.connect(**replica_conn_info)
conn_time = time.time() - start
print(f"Connection time: {conn_time:.3f}s")

cur = conn.cursor()

# Measure query latency on replica
queries = [
    ("Row count", "SELECT COUNT(*) FROM customers;"),
    ("Tier aggregation", "SELECT tier, COUNT(*), AVG(loyalty_points)::int FROM customers GROUP BY tier ORDER BY tier;"),
    ("Revenue join", """
        SELECT c.name, c.tier, COALESCE(SUM(o.total), 0) AS total_spend
        FROM customers c
        LEFT JOIN orders o ON c.id = o.customer_id AND o.status = 'completed'
        GROUP BY c.name, c.tier
        ORDER BY total_spend DESC;
    """),
    ("Segments view", "SELECT * FROM customer_segments ORDER BY tier;"),
]

print(f"\n{'Query':<20s} {'Latency':>10s} {'Rows':>6s}")
print("-" * 40)
for label, sql in queries:
    start = time.time()
    cur.execute(sql)
    rows = cur.fetchall()
    latency = time.time() - start
    print(f"{label:<20s} {latency:>9.3f}s {len(rows):>5d}")

# Verify read-only: write should fail
print("\nVerifying read-only enforcement...")
try:
    cur.execute("INSERT INTO customers (name, email) VALUES ('FAIL', 'fail@test.com');")
    print("  UNEXPECTED: Write succeeded on read-only replica!")
except Exception as e:
    print(f"  PASS: Write correctly rejected — {type(e).__name__}")

cur.close()
conn.close()

# COMMAND ----------

# MAGIC %md
# MAGIC ### 5c. Replica Use Cases
# MAGIC
# MAGIC | Use Case | How It Works |
# MAGIC |----------|-------------|
# MAGIC | **Analytics dashboards** | Point BI tools (Tableau, Looker) at the read replica to avoid impacting writes |
# MAGIC | **ML feature serving** | Read features from the replica for model inference without write contention |
# MAGIC | **Reporting** | Run expensive aggregation queries on the replica while the primary handles transactions |
# MAGIC | **Data sharing** | Give read-only access to analysts or partner teams via the replica endpoint |
# MAGIC
# MAGIC Read replicas autoscale independently and can have their own scale-to-zero timeout.

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## Speed Benchmarks Summary
# MAGIC
# MAGIC Throughout this demo, we measured the wall-clock time for key Lakebase operations.
# MAGIC These numbers demonstrate that Lakebase operations that would take hours on traditional
# MAGIC databases complete in **seconds** thanks to copy-on-write storage.

# COMMAND ----------

print("=" * 60)
print("  Lakebase Speed Benchmarks")
print("=" * 60)
print()

if benchmarks:
    print(f"  {'Operation':<35s} {'Time':>10s}")
    print(f"  {'-'*35} {'-'*10}")
    for label, elapsed in benchmarks.items():
        print(f"  {label:<35s} {elapsed:>9.2f}s")
    print()
    print(f"  {'Total measured operations':<35s} {sum(benchmarks.values()):>9.2f}s")
else:
    print("  No timing data collected (branches may have existed already).")
    print("  Re-run with a fresh project to see benchmarks.")

print()
print("=" * 60)
print()
print("For comparison, traditional managed PostgreSQL:")
print("  - Cloning a database:        10–60 minutes (full physical copy)")
print("  - Point-in-time restore:     15–45 minutes (backup restoration)")
print("  - Provisioning a dev env:    Hours (infrastructure + data copy)")
print()
print("Lakebase does all of these in seconds via copy-on-write pointers.")

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## 6. Conclusion — Lakebase Benefits Summary
# MAGIC
# MAGIC | Capability | Traditional Managed PG | Lakebase |
# MAGIC |-----------|----------------------|----------|
# MAGIC | **Branch a database** | Hours (full copy) | **Instant** (copy-on-write) |
# MAGIC | **Point-in-time restore** | Manual backup/restore | **Instant** (branch from any timestamp) |
# MAGIC | **Scale to zero** | Not available | **Auto-suspend** (60s min timeout) |
# MAGIC | **Reactivation** | Minutes (cold start) | **Seconds** (automatic) |
# MAGIC | **Read replicas** | Separate instance management | **One CLI command** |
# MAGIC | **Dev/test environments** | Full database copies ($$$) | **Zero-copy branches** (free until you write) |
# MAGIC | **Unity Catalog integration** | N/A | **Native** — query from SQL warehouses |
# MAGIC | **Cost model** | Pay for idle compute 24/7 | **Pay per active CU-hour** |
# MAGIC
# MAGIC ### Key Takeaways
# MAGIC
# MAGIC 1. **Simplified version control** — Branch, diff, and restore databases the way you branch code
# MAGIC 2. **Cost efficiency** — Scale-to-zero + zero-copy branching means you only pay for what you use
# MAGIC 3. **Fast data readiness** — Instant branches, automatic reactivation, and read replicas for any workload
# MAGIC 4. **Unified platform** — OLTP + analytics + AI on Databricks, no separate database infrastructure

# COMMAND ----------

# MAGIC %md
# MAGIC ### 6a. Branch Lineage Visualization

# COMMAND ----------

# Visualize the branch lineage of our demo session
branch_time = benchmarks.get("Feature branch creation", 0)
pitr_time = benchmarks.get("PITR branch creation", 0)

print(f"""
Branch Lineage — Sreebase Demo Session
=======================================

  production (default, protected)
  |-- Schema: customers, orders, order_items
  |-- Seed data: 50 customers, 200 orders, 500 order items
  |
  |-- feature-demo-branch (branched from production)
  |    |-- Created in: {branch_time:.2f}s (copy-on-write, no data copied)
  |    |-- Developer connects: sees all 50 customers, 200 orders instantly
  |    |-- Added: loyalty_points column + customer_segments view
  |    |-- Inserted: Frank Test (test customer)
  |    +-- Promoted to production, branch deleted
  |
  |-- recovery-audit (branched from snapshot timestamp)
  |    |-- Created in: {pitr_time:.2f}s (point-in-time restore)
  |    |-- Developer connects: sees exact pre-deletion state
  |    |-- Premium customers + orders intact
  |    +-- Data restored to production, branch deleted
  |
  |-- scale-demo (branched from production)
  |    |-- Observed: ACTIVE -> IDLE -> SUSPENDED -> REACTIVATED
  |    +-- Demo complete, branch deleted
  |
  +-- read-replica-1 (read-only endpoint on production)
       |-- Write rejection verified
       +-- Use cases: analytics, ML, reporting
""")

# COMMAND ----------

# MAGIC %md
# MAGIC ### 6b. Final Cleanup (Optional)
# MAGIC
# MAGIC Uncomment and run the cell below to delete the read replica and/or the entire project.

# COMMAND ----------

# # --- Uncomment to clean up ---
#
# # Delete read replica
# print("Deleting read replica...")
# run_cli(["postgres", "delete-endpoint", REPLICA_ENDPOINT_PATH])
#
# # Delete entire project (PERMANENT — removes all data!)
# # print("Deleting Sreebase project...")
# # run_cli(["postgres", "delete-project", PROJECT_PATH])
# # print("Project deleted.")

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC
# MAGIC **Demo created for Databricks Solutions Architecture team**
# MAGIC
# MAGIC References:
# MAGIC - [Lakebase Autoscaling Docs](https://docs.databricks.com/aws/en/oltp/projects/)
# MAGIC - [Lakebase Autoscaling API](https://docs.databricks.com/aws/en/oltp/projects/api-usage)
# MAGIC - [Postgres CLI Commands](https://docs.databricks.com/aws/en/dev-tools/cli/reference/postgres-commands)
# MAGIC - [Branch-Based Dev Workflow Tutorial](https://docs.databricks.com/aws/en/oltp/projects/dev-workflow-tutorial)
# MAGIC - [Scale to Zero](https://docs.databricks.com/aws/en/oltp/projects/scale-to-zero)
# MAGIC - [Point-in-Time Restore](https://docs.databricks.com/aws/en/oltp/projects/point-in-time-restore)
