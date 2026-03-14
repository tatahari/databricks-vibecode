# Databricks notebook source
# MAGIC %md
# MAGIC # 02 - Bronze Layer: Raw Data Ingestion
# MAGIC
# MAGIC **Purpose:** Demonstrate the Bronze layer of the Medallion architecture for BMS.
# MAGIC
# MAGIC ## Bronze Layer Principles
# MAGIC - **Append-only** Delta tables, one per source or domain
# MAGIC - Schema as close to source as possible
# MAGIC - Only add technical columns: `ingest_timestamp`, `source_system`, `event_date`
# MAGIC - No business logic, no transformations
# MAGIC - Data retained since inception (~2012) for historical analysis
# MAGIC
# MAGIC ## Source Systems Simulated
# MAGIC | Source | System | Ingestion Path |
# MAGIC |--------|--------|----------------|
# MAGIC | User Master | MariaDB / MongoDB | Direct CDC → Databricks |
# MAGIC | Web Events | Google Analytics | GA → BigQuery → S3 → Databricks |
# MAGIC | Transactions | MySQL | Direct CDC → Databricks |
# MAGIC
# MAGIC > **Note:** In notebook 01, we already wrote raw data to Bronze tables.
# MAGIC > This notebook focuses on optimizing Bronze tables and applying governance.

# COMMAND ----------

# MAGIC %run ./00_config

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Apply Liquid Clustering to Bronze Tables
# MAGIC
# MAGIC **Why Liquid Clustering over Partitioning?**
# MAGIC
# MAGIC Per the discussion with BMS (Comment 3 from Nishant):
# MAGIC > "I don't think Databricks allows both partitioning and clustering on a single table"
# MAGIC
# MAGIC **Correct.** In Databricks, Liquid Clustering (`CLUSTER BY`) and Physical Partitioning
# MAGIC (`PARTITIONED BY`) are **mutually exclusive**. Liquid Clustering is the recommended approach because:
# MAGIC
# MAGIC 1. **Flexibility:** Cluster by multiple columns without rigid folder hierarchy
# MAGIC 2. **No small file problem:** Automatically manages file sizes
# MAGIC 3. **Partition evolution:** Change clustering keys without full table rewrite
# MAGIC 4. **Replaces Z-Ordering:** Single unified optimization strategy
# MAGIC
# MAGIC > BMS currently uses `event_date` AND `event_name` as partition columns.
# MAGIC > Partitioning by `event_name` causes **over-partitioning** (too many small files).
# MAGIC > Liquid Clustering solves this.

# COMMAND ----------

# MAGIC %md
# MAGIC ### Apply Liquid Clustering

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Web Events: Cluster by event_date and user_id for optimal query patterns
# MAGIC ALTER TABLE bms_demo.bronze.web_events_raw
# MAGIC CLUSTER BY (event_date, user_id);

# COMMAND ----------

# MAGIC %sql
# MAGIC -- User Raw: Cluster by user_id for lookup patterns
# MAGIC ALTER TABLE bms_demo.bronze.user_raw
# MAGIC CLUSTER BY (user_id);

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Transactions: Cluster by txn_date and user_id
# MAGIC ALTER TABLE bms_demo.bronze.txn_raw
# MAGIC CLUSTER BY (txn_date, user_id);

# COMMAND ----------

# MAGIC %md
# MAGIC ### Trigger Optimization (Liquid Clustering compaction)

# COMMAND ----------

# MAGIC %sql
# MAGIC OPTIMIZE bms_demo.bronze.web_events_raw;

# COMMAND ----------

# MAGIC %sql
# MAGIC OPTIMIZE bms_demo.bronze.user_raw;

# COMMAND ----------

# MAGIC %sql
# MAGIC OPTIMIZE bms_demo.bronze.txn_raw;

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Apply Column-Level Masking (Unity Catalog Governance)
# MAGIC
# MAGIC This is **critical** to demonstrate the masking challenge BMS faces.
# MAGIC Column masks on Bronze tables **block incremental refresh** on downstream materialized views.
# MAGIC
# MAGIC We'll apply masks to PII columns, then show the workaround in notebook 05.

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Create a masking function for email
# MAGIC CREATE OR REPLACE FUNCTION bms_demo.bronze.mask_email(email STRING)
# MAGIC RETURNS STRING
# MAGIC RETURN CASE
# MAGIC   WHEN is_account_group_member('pii-readers') THEN email
# MAGIC   ELSE CONCAT(LEFT(email, 2), '***@***.com')
# MAGIC END;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Create a masking function for phone numbers
# MAGIC CREATE OR REPLACE FUNCTION bms_demo.bronze.mask_phone(phone STRING)
# MAGIC RETURNS STRING
# MAGIC RETURN CASE
# MAGIC   WHEN is_account_group_member('pii-readers') THEN phone
# MAGIC   ELSE CONCAT('+91XXXXX', RIGHT(phone, 4))
# MAGIC END;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Create a masking function for IP addresses
# MAGIC CREATE OR REPLACE FUNCTION bms_demo.bronze.mask_ip(ip STRING)
# MAGIC RETURNS STRING
# MAGIC RETURN CASE
# MAGIC   WHEN is_account_group_member('pii-readers') THEN ip
# MAGIC   ELSE 'xxx.xxx.xxx.xxx'
# MAGIC END;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Apply masks to user_raw table
# MAGIC ALTER TABLE bms_demo.bronze.user_raw
# MAGIC ALTER COLUMN email SET MASK bms_demo.bronze.mask_email;
# MAGIC
# MAGIC ALTER TABLE bms_demo.bronze.user_raw
# MAGIC ALTER COLUMN phone SET MASK bms_demo.bronze.mask_phone;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Apply masks to web_events_raw table
# MAGIC ALTER TABLE bms_demo.bronze.web_events_raw
# MAGIC ALTER COLUMN ip_address SET MASK bms_demo.bronze.mask_ip;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Apply mask to transactions table
# MAGIC ALTER TABLE bms_demo.bronze.txn_raw
# MAGIC ALTER COLUMN email SET MASK bms_demo.bronze.mask_email;

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Enable Row Tracking for Incremental Refresh
# MAGIC
# MAGIC Row tracking is required for incremental materialized view refresh.
# MAGIC We enable it here at the Bronze level.

# COMMAND ----------

# MAGIC %sql
# MAGIC ALTER TABLE bms_demo.bronze.web_events_raw
# MAGIC SET TBLPROPERTIES ('delta.enableRowTracking' = 'true');
# MAGIC
# MAGIC ALTER TABLE bms_demo.bronze.user_raw
# MAGIC SET TBLPROPERTIES ('delta.enableRowTracking' = 'true');
# MAGIC
# MAGIC ALTER TABLE bms_demo.bronze.txn_raw
# MAGIC SET TBLPROPERTIES ('delta.enableRowTracking' = 'true');

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Demonstrate the Masking Problem
# MAGIC
# MAGIC **Key Pain Point:** Even though we only need `user_id` and `event_name` for analytics,
# MAGIC the presence of column masks on the *source table* blocks incremental MV refresh.
# MAGIC
# MAGIC This is the exact problem BMS faces with their 30+ materialized views.

# COMMAND ----------

# MAGIC %sql
# MAGIC -- This MV will NOT support incremental refresh because the source has column masks
# MAGIC -- Even though we don't select any masked columns!
# MAGIC CREATE OR REPLACE MATERIALIZED VIEW bms_demo.bronze.demo_mv_blocked AS
# MAGIC SELECT
# MAGIC   event_date,
# MAGIC   event_name,
# MAGIC   COUNT(*) AS event_count,
# MAGIC   COUNT(DISTINCT user_id) AS unique_users
# MAGIC FROM bms_demo.bronze.web_events_raw
# MAGIC GROUP BY event_date, event_name;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Check refresh mode - will show FULL, not INCREMENTAL
# MAGIC DESCRIBE EXTENDED bms_demo.bronze.demo_mv_blocked;

# COMMAND ----------

# MAGIC %md
# MAGIC > **Takeaway:** The materialized view above uses only `event_date`, `event_name`,
# MAGIC > and `user_id` — none of which are masked. Yet because the *source table*
# MAGIC > (`web_events_raw`) has column masks on `ip_address`, incremental refresh is blocked.
# MAGIC >
# MAGIC > This is why BMS's 30+ materialized views all do **full refresh**, causing
# MAGIC > high costs and slow performance. Notebook 05 shows the solution.

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Bronze Layer Summary

# COMMAND ----------

import pyspark.sql.functions as F

print("=" * 70)
print("Bronze Layer Summary")
print("=" * 70)
for table in ["user_raw", "web_events_raw", "txn_raw"]:
    fqn = f"{BRONZE}.{table}"
    df = spark.table(fqn)
    count = df.count()
    cols = len(df.columns)
    print(f"  {fqn}")
    print(f"    Rows: {count:>12,}  |  Columns: {cols}")

# Show masking info
print("\nColumn Masks Applied:")
print("  bronze.user_raw       → email, phone")
print("  bronze.web_events_raw → ip_address")
print("  bronze.txn_raw        → email")
print("\nLiquid Clustering Applied:")
print("  bronze.web_events_raw → (event_date, user_id)")
print("  bronze.user_raw       → (user_id)")
print("  bronze.txn_raw        → (txn_date, user_id)")
print("=" * 70)
