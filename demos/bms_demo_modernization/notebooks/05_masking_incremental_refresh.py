# Databricks notebook source
# MAGIC %md
# MAGIC # 05 - Column Masking Workarounds & Incremental Refresh
# MAGIC
# MAGIC **Purpose:** Demonstrate the solution to BMS's core pain point — column-level masking
# MAGIC blocking incremental refresh on materialized views.
# MAGIC
# MAGIC ## The Problem
# MAGIC Databricks **does not** allow incremental refresh on materialized views whose
# MAGIC sources have column masks or row filters. BMS has 30+ materialized views that are
# MAGIC all forced into **full refresh**, causing high costs and slow performance.
# MAGIC
# MAGIC ## Two Solution Patterns
# MAGIC
# MAGIC | Pattern | Approach | When to Use |
# MAGIC |---------|----------|-------------|
# MAGIC | **A: Secure Bronze, Unmasked Silver** | Silver excludes PII entirely | Default recommendation |
# MAGIC | **B: Analytics-Only Derived Tables** | Parallel tables without masks | When masking policies can't be modified |
# MAGIC
# MAGIC ## What This Notebook Demonstrates
# MAGIC 1. The masking problem (MV can't do incremental refresh)
# MAGIC 2. Pattern A: Silver tables without PII → incremental MVs work
# MAGIC 3. Pattern B: Explicit analytics-only tables → incremental MVs work
# MAGIC 4. Incremental refresh in action with `REFRESH MATERIALIZED VIEW`
# MAGIC 5. Lakeflow/DLT pipeline alternative for streaming incremental sync
# MAGIC
# MAGIC > **Comment 4 from Nishant:** "Do add details on the approach for creating derived tables?"
# MAGIC > This notebook implements the full approach from the linked document.
# MAGIC
# MAGIC > **Comment 5 from Nishant:** "How to add data to Silver table? Would it require a new pipeline
# MAGIC > or can it be done using matview to auto refresh?"
# MAGIC > This notebook shows both approaches: batch MERGE and streaming DLT pipeline.

# COMMAND ----------

# MAGIC %run ./00_config

# COMMAND ----------

import pyspark.sql.functions as F

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Demonstrate the Masking Problem
# MAGIC
# MAGIC First, let's confirm that MVs on masked Bronze tables cannot do incremental refresh.

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Check which columns have masks in the Bronze schema
# MAGIC -- In a real environment, you'd query system.information_schema.column_masks
# MAGIC -- For this demo, we applied masks in notebook 02
# MAGIC SELECT 'bronze.user_raw' AS table_name, 'email' AS masked_column
# MAGIC UNION ALL
# MAGIC SELECT 'bronze.user_raw', 'phone'
# MAGIC UNION ALL
# MAGIC SELECT 'bronze.web_events_raw', 'ip_address'
# MAGIC UNION ALL
# MAGIC SELECT 'bronze.txn_raw', 'email';

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Attempt to create an incremental MV on masked Bronze table
# MAGIC -- This will default to FULL refresh even though we don't select masked columns
# MAGIC CREATE OR REPLACE MATERIALIZED VIEW bms_demo.bronze.mv_daily_events_from_bronze AS
# MAGIC SELECT
# MAGIC   event_date,
# MAGIC   event_name,
# MAGIC   channel,
# MAGIC   COUNT(*) AS event_count,
# MAGIC   COUNT(DISTINCT user_id) AS unique_users
# MAGIC FROM bms_demo.bronze.web_events_raw
# MAGIC GROUP BY event_date, event_name, channel;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Verify: this MV can only do FULL refresh (because source has column masks)
# MAGIC DESCRIBE EXTENDED bms_demo.bronze.mv_daily_events_from_bronze;

# COMMAND ----------

# MAGIC %md
# MAGIC > **Result:** The MV above uses `event_date`, `event_name`, `channel`, and `user_id` —
# MAGIC > **none of which are masked**. Yet because `web_events_raw` has a mask on `ip_address`,
# MAGIC > the entire table is ineligible for incremental MV sources.
# MAGIC >
# MAGIC > With 30+ MVs doing full refresh on tables with billions of rows,
# MAGIC > BMS faces **high costs and slow refresh times**.

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## 2. Pattern A: Secure Bronze, Unmasked Silver
# MAGIC
# MAGIC **The recommended approach.** Silver tables exclude PII columns entirely.
# MAGIC Since Silver has no column masks, MVs built on Silver can use incremental refresh.
# MAGIC
# MAGIC We already created these Silver tables in notebook 03. Now let's build MVs on them.

# COMMAND ----------

# MAGIC %sql
# MAGIC -- MV on SILVER (no column masks) → supports incremental refresh!
# MAGIC CREATE OR REPLACE MATERIALIZED VIEW bms_demo.gold.mv_daily_events_incremental AS
# MAGIC SELECT
# MAGIC   event_date,
# MAGIC   event_name,
# MAGIC   channel,
# MAGIC   COUNT(*) AS event_count,
# MAGIC   COUNT(DISTINCT user_id) AS unique_users
# MAGIC FROM bms_demo.silver.web_events_clean  -- No column masks!
# MAGIC GROUP BY event_date, event_name, channel;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Verify: this MV should support INCREMENTAL refresh
# MAGIC DESCRIBE EXTENDED bms_demo.gold.mv_daily_events_incremental;

# COMMAND ----------

# MAGIC %md
# MAGIC > **Result:** The same MV definition, but sourced from `silver.web_events_clean`
# MAGIC > (which has no column masks), now supports **incremental refresh**.
# MAGIC >
# MAGIC > **Cost savings:** Instead of re-processing billions of rows on every refresh,
# MAGIC > only new/changed rows are processed. For BMS's 30+ MVs, this is a massive win.

# COMMAND ----------

# MAGIC %md
# MAGIC ### Test Incremental Refresh

# COMMAND ----------

# MAGIC %sql
# MAGIC -- First refresh (will be full since it's the first time)
# MAGIC REFRESH MATERIALIZED VIEW bms_demo.gold.mv_daily_events_incremental;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Check row count
# MAGIC SELECT COUNT(*) AS row_count FROM bms_demo.gold.mv_daily_events_incremental;

# COMMAND ----------

# MAGIC %md
# MAGIC ### Simulate Incremental Data Arrival
# MAGIC
# MAGIC Insert new events into Silver and refresh — only new data is processed.

# COMMAND ----------

# Insert a small batch of new events to simulate daily data arrival
new_events = (
    spark.table(f"{SILVER}.web_events_clean")
    .limit(100)
    .withColumn("event_date", F.lit("2025-01-15").cast("date"))
    .withColumn("event_ts", F.lit("2025-01-15 10:00:00").cast("timestamp"))
    .withColumn("event_id", F.concat(F.lit("NEW_"), F.monotonically_increasing_id().cast("string")))
)

new_events.write.mode("append").saveAsTable(f"{SILVER}.web_events_clean")
print(f"Appended {new_events.count()} new events for 2025-01-15")

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Incremental refresh: only processes the 100 new rows, not the entire table!
# MAGIC REFRESH MATERIALIZED VIEW bms_demo.gold.mv_daily_events_incremental;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Verify new data appears
# MAGIC SELECT * FROM bms_demo.gold.mv_daily_events_incremental
# MAGIC WHERE event_date = '2025-01-15'
# MAGIC ORDER BY event_count DESC;

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## 3. Pattern B: Analytics-Only Derived Tables
# MAGIC
# MAGIC **For when you cannot modify existing masking policies.**
# MAGIC
# MAGIC Creates explicit analytics-only Delta tables that:
# MAGIC - Drop masked columns before writing
# MAGIC - Live in a separate `silver_analytics` schema with its own ACLs
# MAGIC - Enable incremental MV refresh as sources
# MAGIC
# MAGIC > This is from the linked approach document that Nishant requested details on (Comment 4).

# COMMAND ----------

# MAGIC %md
# MAGIC ### Step 1: Create Analytics Schema (already done in 00_config)

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Verify analytics schema exists
# MAGIC SHOW TABLES IN bms_demo.silver_analytics;

# COMMAND ----------

# MAGIC %md
# MAGIC ### Step 2: Create Derived Analytics Tables (Excluding Masked Columns)

# COMMAND ----------

# MAGIC %sql
# MAGIC -- User dimension: analytics-only, no PII
# MAGIC CREATE OR REPLACE TABLE bms_demo.silver_analytics.user_dim
# MAGIC CLUSTER BY (user_id)
# MAGIC COMMENT 'Derived from bronze.user_raw. PII columns (email, phone) excluded.'
# MAGIC AS
# MAGIC SELECT
# MAGIC   user_id,
# MAGIC   registration_date,
# MAGIC   account_status,
# MAGIC   subscription_tier,
# MAGIC   preferred_language,
# MAGIC   city,
# MAGIC   country,
# MAGIC   device_type,
# MAGIC   created_at,
# MAGIC   updated_at
# MAGIC FROM bms_demo.bronze.user_raw;
# MAGIC
# MAGIC ALTER TABLE bms_demo.silver_analytics.user_dim
# MAGIC SET TBLPROPERTIES ('delta.enableRowTracking' = 'true');

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Web events: analytics-only, masked columns excluded
# MAGIC CREATE OR REPLACE TABLE bms_demo.silver_analytics.web_events_clean
# MAGIC CLUSTER BY (event_date, user_id)
# MAGIC COMMENT 'Derived from bronze.web_events_raw. Masked columns (ip_address) excluded.'
# MAGIC AS
# MAGIC SELECT
# MAGIC   event_id,
# MAGIC   event_ts,
# MAGIC   event_date,
# MAGIC   user_id,
# MAGIC   session_id,
# MAGIC   event_name,
# MAGIC   page_url,
# MAGIC   referrer_url,
# MAGIC   device_type,
# MAGIC   channel,
# MAGIC   geo_country,
# MAGIC   geo_city,
# MAGIC   platform
# MAGIC   -- NOT selecting: ip_address (masked), user_agent, screen_resolution
# MAGIC FROM bms_demo.bronze.web_events_raw;
# MAGIC
# MAGIC ALTER TABLE bms_demo.silver_analytics.web_events_clean
# MAGIC SET TBLPROPERTIES ('delta.enableRowTracking' = 'true');

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Transactions: analytics-only, email replaced with surrogate key
# MAGIC CREATE OR REPLACE TABLE bms_demo.silver_analytics.transactions_clean
# MAGIC CLUSTER BY (txn_date, user_id)
# MAGIC COMMENT 'Derived from bronze.txn_raw. Email replaced with surrogate key.'
# MAGIC AS
# MAGIC SELECT
# MAGIC   txn_id,
# MAGIC   user_id,
# MAGIC   txn_date,
# MAGIC   txn_timestamp,
# MAGIC   txn_amount,
# MAGIC   currency,
# MAGIC   payment_method,
# MAGIC   num_tickets,
# MAGIC   event_category,
# MAGIC   event_name,
# MAGIC   venue_name,
# MAGIC   venue_id,
# MAGIC   city,
# MAGIC   txn_status,
# MAGIC   coupon_code,
# MAGIC   sha2(concat(email, 'bms-demo-salt'), 256) AS email_surrogate_key
# MAGIC FROM bms_demo.bronze.txn_raw;
# MAGIC
# MAGIC ALTER TABLE bms_demo.silver_analytics.transactions_clean
# MAGIC SET TBLPROPERTIES ('delta.enableRowTracking' = 'true');

# COMMAND ----------

# MAGIC %md
# MAGIC ### Step 3: Build Incremental MVs on Analytics Tables

# COMMAND ----------

# MAGIC %sql
# MAGIC -- MV on analytics-only table → supports incremental refresh
# MAGIC CREATE OR REPLACE MATERIALIZED VIEW bms_demo.gold.mv_pattern_b_daily_events AS
# MAGIC SELECT
# MAGIC   event_date,
# MAGIC   event_name,
# MAGIC   channel,
# MAGIC   device_type,
# MAGIC   COUNT(*) AS event_count,
# MAGIC   COUNT(DISTINCT user_id) AS unique_users
# MAGIC FROM bms_demo.silver_analytics.web_events_clean
# MAGIC GROUP BY event_date, event_name, channel, device_type;

# COMMAND ----------

# MAGIC %sql
# MAGIC DESCRIBE EXTENDED bms_demo.gold.mv_pattern_b_daily_events;

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## 4. Keeping Analytics Tables in Sync
# MAGIC
# MAGIC > **Comment 5 from Nishant:** "How to add data to Silver tables?
# MAGIC > Would it require a new pipeline or can it be done using matview to auto refresh?"
# MAGIC
# MAGIC **Two options:**

# COMMAND ----------

# MAGIC %md
# MAGIC ### Option A: Batch Sync with MERGE INTO (Daily/Hourly Job)
# MAGIC
# MAGIC For append-only sources, a simple INSERT can suffice.
# MAGIC Use MERGE when you need to handle late arrivals or corrections.

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Daily sync: append new events from Bronze to analytics table
# MAGIC -- For pure append-only (BMS's typical pattern), this is simplest
# MAGIC INSERT INTO bms_demo.silver_analytics.web_events_clean
# MAGIC SELECT
# MAGIC   event_id, event_ts, event_date,
# MAGIC   user_id, session_id, event_name,
# MAGIC   page_url, referrer_url, device_type,
# MAGIC   channel, geo_country, geo_city, platform
# MAGIC FROM bms_demo.bronze.web_events_raw
# MAGIC WHERE event_date = current_date() - INTERVAL 1 DAY
# MAGIC   AND event_id NOT IN (
# MAGIC     SELECT event_id FROM bms_demo.silver_analytics.web_events_clean
# MAGIC     WHERE event_date = current_date() - INTERVAL 1 DAY
# MAGIC   );

# COMMAND ----------

# MAGIC %md
# MAGIC ### Option B: MERGE for Late/Corrected Data

# COMMAND ----------

# MAGIC %sql
# MAGIC -- MERGE pattern: handles late arrivals and corrections
# MAGIC -- Only needed when data can arrive late or be corrected
# MAGIC -- (Per Comment 2: BMS data is append-only, so MERGE is optional)
# MAGIC
# MAGIC MERGE INTO bms_demo.silver_analytics.web_events_clean AS target
# MAGIC USING (
# MAGIC   SELECT
# MAGIC     event_id, event_ts, event_date,
# MAGIC     user_id, session_id, event_name,
# MAGIC     page_url, referrer_url, device_type,
# MAGIC     channel, geo_country, geo_city, platform
# MAGIC   FROM bms_demo.bronze.web_events_raw
# MAGIC   WHERE event_date >= current_date() - INTERVAL 3 DAY
# MAGIC ) AS source
# MAGIC ON target.event_id = source.event_id
# MAGIC WHEN NOT MATCHED THEN INSERT *;

# COMMAND ----------

# MAGIC %md
# MAGIC ### Option C: Lakeflow / DLT Streaming Pipeline (Recommended for Production)
# MAGIC
# MAGIC For production, use a Lakeflow Declarative Pipeline for continuous streaming sync.
# MAGIC
# MAGIC ```python
# MAGIC # This would be in a separate DLT pipeline file
# MAGIC import dlt
# MAGIC
# MAGIC @dlt.table(
# MAGIC     name="web_events_clean",
# MAGIC     schema="bms_catalog.silver_analytics",
# MAGIC     comment="Streaming derived table - PII excluded",
# MAGIC     table_properties={"delta.enableRowTracking": "true"}
# MAGIC )
# MAGIC def web_events_clean():
# MAGIC     return (
# MAGIC         spark.readStream
# MAGIC              .table("bms_catalog.bronze.web_events_raw")
# MAGIC              .select(
# MAGIC                  "event_id", "event_ts", "event_date",
# MAGIC                  "user_id", "session_id", "event_name",
# MAGIC                  "page_url", "referrer_url", "device_type",
# MAGIC                  "channel", "geo_country", "geo_city", "platform"
# MAGIC              )
# MAGIC     )
# MAGIC ```
# MAGIC
# MAGIC > **Benefit:** As new rows land in Bronze, they flow to analytics tables automatically.
# MAGIC > No manual scheduling needed. Combined with incremental MVs, the entire pipeline
# MAGIC > from raw data to dashboard refreshes incrementally.

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## 5. Performance Comparison: Full vs Incremental Refresh

# COMMAND ----------

# MAGIC %md
# MAGIC ### Full Refresh (Bronze-based MV)

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Time the full refresh on Bronze-based MV
# MAGIC REFRESH MATERIALIZED VIEW bms_demo.bronze.mv_daily_events_from_bronze;

# COMMAND ----------

# MAGIC %md
# MAGIC ### Incremental Refresh (Silver-based MV)

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Time the incremental refresh on Silver-based MV
# MAGIC -- Should be significantly faster since only new rows are processed
# MAGIC REFRESH MATERIALIZED VIEW bms_demo.gold.mv_daily_events_incremental;

# COMMAND ----------

# MAGIC %md
# MAGIC > **Expected result:** The Silver-based incremental refresh should be significantly faster,
# MAGIC > especially after the initial load. With BMS's data volumes (billions of rows,
# MAGIC > retained since 2012), the difference between full and incremental refresh
# MAGIC > translates to **hours saved per day** and **significant cost reduction**.

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## 6. Governance Summary
# MAGIC
# MAGIC | Layer | PII Present | Column Masks | MV Refresh Mode | Access |
# MAGIC |-------|-------------|-------------|-----------------|--------|
# MAGIC | **Bronze** | Yes | Yes | Full only | Restricted (ETL + PII-readers) |
# MAGIC | **Silver** | No (excluded) | No | **Incremental** | Analytics team |
# MAGIC | **Silver Analytics** | No (Pattern B) | No | **Incremental** | Analytics team |
# MAGIC | **Gold** | No | No | **Incremental** | All dashboard users |
# MAGIC
# MAGIC **Key takeaway:** By separating PII governance (Bronze) from analytics performance (Silver/Gold),
# MAGIC BMS can have both strong data protection AND fast incremental refresh.

# COMMAND ----------

# MAGIC %md
# MAGIC ## 7. Cleanup (Optional)
# MAGIC
# MAGIC Uncomment to remove demo objects.

# COMMAND ----------

# # Uncomment to clean up
# spark.sql("DROP MATERIALIZED VIEW IF EXISTS bms_demo.bronze.mv_daily_events_from_bronze")
# spark.sql("DROP MATERIALIZED VIEW IF EXISTS bms_demo.bronze.demo_mv_blocked")
# spark.sql("DROP MATERIALIZED VIEW IF EXISTS bms_demo.gold.mv_daily_events_incremental")
# spark.sql("DROP MATERIALIZED VIEW IF EXISTS bms_demo.gold.mv_pattern_b_daily_events")
