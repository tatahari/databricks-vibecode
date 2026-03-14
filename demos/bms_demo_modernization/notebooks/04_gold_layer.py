# Databricks notebook source
# MAGIC %md
# MAGIC # 04 - Gold Layer: Business-Ready Aggregates & HLL Sketches
# MAGIC
# MAGIC **Purpose:** Demonstrate the Gold layer with pre-aggregated business metrics and
# MAGIC HyperLogLog (HLL) sketches for flexible distinct counting.
# MAGIC
# MAGIC ## Gold Layer Principles
# MAGIC - Business-centric, query-optimized tables for dashboards
# MAGIC - All distinct counting and heavy aggregation happens here
# MAGIC - Stable grains designed for specific business questions
# MAGIC - Star-like schema: wide fact + few dimensions for minimal joins
# MAGIC
# MAGIC ## Tables Created
# MAGIC | Table | Grain | Business Question |
# MAGIC |-------|-------|-------------------|
# MAGIC | `daily_event_user_metrics` | date + event + channel + device | Unique users per event/channel/device per day |
# MAGIC | `daily_unique_users` | date | Total unique users per day |
# MAGIC | `marketing_attribution` | user + campaign | User-level conversion by campaign |
# MAGIC | `management_summary` | date | Top KPIs at day level |
# MAGIC | `user_sketches` | date + dimensions | HLL sketches for flexible ad-hoc grouping |
# MAGIC
# MAGIC ## The "Sum-of-Distincts" Problem
# MAGIC > **Why pre-aggregate?** If a dashboard sums `unique_users` across rows of a lower-grain
# MAGIC > table, the total will be **wrong** (overcounted). Pre-aggregating at the correct grain
# MAGIC > ensures dashboards read correct numbers from a single, properly aggregated table.

# COMMAND ----------

# MAGIC %run ./00_config

# COMMAND ----------

import pyspark.sql.functions as F
from pyspark.sql.window import Window

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Daily Event-User Metrics
# MAGIC
# MAGIC **Business Question:** "How many unique users triggered event X per day, per channel, per device?"
# MAGIC
# MAGIC Grain: `(event_date, event_name, channel, device_type)`

# COMMAND ----------

events_silver = spark.table(f"{SILVER}.web_events_clean")

daily_event_metrics = (
    events_silver
    .groupBy("event_date", "event_name", "channel", "device_type")
    .agg(
        F.countDistinct("user_id").alias("unique_users"),
        F.count("*").alias("event_count"),
        F.countDistinct("session_id").alias("unique_sessions"),
        F.min("event_ts").alias("first_event_ts"),
        F.max("event_ts").alias("last_event_ts")
    )
    .withColumn("gold_processed_at", F.current_timestamp())
)

(daily_event_metrics.write
 .mode("overwrite")
 .option("overwriteSchema", "true")
 .saveAsTable(f"{GOLD}.daily_event_user_metrics")
)

spark.sql(f"ALTER TABLE {GOLD}.daily_event_user_metrics CLUSTER BY (event_date, event_name)")

print(f"Gold daily_event_user_metrics: {spark.table(f'{GOLD}.daily_event_user_metrics').count():,} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ### Demonstrate Correct vs Incorrect Distinct Counts
# MAGIC
# MAGIC This is the **core value proposition** of the Gold layer design.

# COMMAND ----------

# MAGIC %md
# MAGIC #### WRONG: Sum of per-row unique users (overcounts!)

# COMMAND ----------

# MAGIC %sql
# MAGIC -- WRONG APPROACH: Summing unique_users across rows gives inflated numbers
# MAGIC -- because the same user can appear in multiple channels/devices
# MAGIC SELECT
# MAGIC   event_date,
# MAGIC   SUM(unique_users) AS wrong_total_unique_users
# MAGIC FROM bms_demo.gold.daily_event_user_metrics
# MAGIC WHERE event_date = '2024-06-15'
# MAGIC GROUP BY event_date;

# COMMAND ----------

# MAGIC %md
# MAGIC #### CORRECT: Count distinct from Silver at the right grain

# COMMAND ----------

# MAGIC %sql
# MAGIC -- CORRECT APPROACH: Go to Silver for cross-dimension distinct counts
# MAGIC -- OR use a Gold table at the correct grain (daily_unique_users below)
# MAGIC SELECT
# MAGIC   event_date,
# MAGIC   COUNT(DISTINCT user_id) AS correct_total_unique_users
# MAGIC FROM bms_demo.silver.web_events_clean
# MAGIC WHERE event_date = '2024-06-15'
# MAGIC GROUP BY event_date;

# COMMAND ----------

# MAGIC %md
# MAGIC > **Takeaway:** The Gold `daily_event_user_metrics` table gives correct counts
# MAGIC > *within* its grain. For cross-grain totals, use the dedicated `daily_unique_users` table below.

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Daily Unique Users
# MAGIC
# MAGIC **Business Question:** "How many unique users did we have per day overall?"
# MAGIC
# MAGIC Grain: `(event_date)`

# COMMAND ----------

daily_unique = (
    events_silver
    .groupBy("event_date")
    .agg(
        F.countDistinct("user_id").alias("daily_unique_users"),
        F.countDistinct("session_id").alias("daily_unique_sessions"),
        F.count("*").alias("total_events")
    )
    .withColumn("events_per_user", F.round(F.col("total_events") / F.col("daily_unique_users"), 2))
    .withColumn("gold_processed_at", F.current_timestamp())
)

(daily_unique.write
 .mode("overwrite")
 .option("overwriteSchema", "true")
 .saveAsTable(f"{GOLD}.daily_unique_users")
)

spark.sql(f"ALTER TABLE {GOLD}.daily_unique_users CLUSTER BY (event_date)")

print(f"Gold daily_unique_users: {spark.table(f'{GOLD}.daily_unique_users').count():,} rows")
display(spark.table(f"{GOLD}.daily_unique_users").orderBy(F.desc("event_date")).limit(10))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Marketing Attribution
# MAGIC
# MAGIC **Business Question:** "What are user-level conversions by campaign/channel?"
# MAGIC
# MAGIC Joins sessions with transactions for attribution.

# COMMAND ----------

sessions = spark.table(f"{SILVER}.sessions")
txns = spark.table(f"{SILVER}.transactions_clean")

# Attribution: first-touch channel per user, then join with transactions
first_touch = (
    sessions
    .withColumn(
        "rn",
        F.row_number().over(
            Window.partitionBy("user_id").orderBy("session_start")
        )
    )
    .filter(F.col("rn") == 1)
    .select(
        "user_id",
        F.col("channel").alias("first_touch_channel"),
        F.col("device_type").alias("first_touch_device"),
        F.col("session_date").alias("first_visit_date")
    )
)

# User-level transaction summary
user_txns = (
    txns
    .filter(F.col("txn_status") == "completed")
    .groupBy("user_id")
    .agg(
        F.count("*").alias("total_bookings"),
        F.sum("txn_amount").alias("lifetime_revenue"),
        F.min("txn_date").alias("first_booking_date"),
        F.max("txn_date").alias("last_booking_date"),
        F.sum("num_tickets").alias("total_tickets")
    )
)

# Join for attribution
marketing_attr = (
    first_touch
    .join(user_txns, "user_id", "left")
    .withColumn("has_converted", F.when(F.col("total_bookings") > 0, True).otherwise(False))
    .withColumn("days_to_first_booking",
        F.when(
            F.col("first_booking_date").isNotNull(),
            F.datediff("first_booking_date", "first_visit_date")
        )
    )
    .withColumn("gold_processed_at", F.current_timestamp())
)

(marketing_attr.write
 .mode("overwrite")
 .option("overwriteSchema", "true")
 .saveAsTable(f"{GOLD}.marketing_attribution")
)

spark.sql(f"ALTER TABLE {GOLD}.marketing_attribution CLUSTER BY (first_touch_channel)")

print(f"Gold marketing_attribution: {spark.table(f'{GOLD}.marketing_attribution').count():,} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ### Channel Performance Summary

# COMMAND ----------

display(
    spark.table(f"{GOLD}.marketing_attribution")
    .groupBy("first_touch_channel")
    .agg(
        F.count("*").alias("total_users"),
        F.sum(F.col("has_converted").cast("int")).alias("converted_users"),
        F.round(
            F.sum(F.col("has_converted").cast("int")) / F.count("*") * 100, 2
        ).alias("conversion_rate_pct"),
        F.round(F.avg("lifetime_revenue"), 2).alias("avg_lifetime_revenue"),
        F.round(F.sum("lifetime_revenue"), 2).alias("total_revenue")
    )
    .orderBy(F.desc("total_revenue"))
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Management Summary (Top KPIs)
# MAGIC
# MAGIC **Business Question:** "What are our top KPIs at the daily level?"
# MAGIC
# MAGIC Combines web events and transaction metrics for executive dashboards.

# COMMAND ----------

# Daily web metrics
daily_web = (
    events_silver
    .groupBy("event_date")
    .agg(
        F.countDistinct("user_id").alias("dau"),
        F.countDistinct("session_id").alias("daily_sessions"),
        F.count("*").alias("total_events"),
        F.sum(F.when(F.col("event_name") == "purchase_complete", 1).otherwise(0)).alias("purchases"),
        F.sum(F.when(F.col("event_name") == "search", 1).otherwise(0)).alias("searches"),
        F.sum(F.when(F.col("event_name") == "add_to_cart", 1).otherwise(0)).alias("add_to_carts")
    )
)

# Daily transaction metrics
daily_txn = (
    spark.table(f"{SILVER}.transactions_clean")
    .filter(F.col("txn_status") == "completed")
    .groupBy("txn_date")
    .agg(
        F.count("*").alias("completed_bookings"),
        F.sum("txn_amount").alias("daily_revenue"),
        F.avg("txn_amount").alias("avg_booking_value"),
        F.sum("num_tickets").alias("tickets_sold"),
        F.countDistinct("user_id").alias("booking_users")
    )
)

# Join
mgmt_summary = (
    daily_web
    .join(daily_txn, daily_web.event_date == daily_txn.txn_date, "left")
    .select(
        "event_date",
        "dau", "daily_sessions", "total_events",
        "purchases", "searches", "add_to_carts",
        F.coalesce("completed_bookings", F.lit(0)).alias("completed_bookings"),
        F.coalesce("daily_revenue", F.lit(0.0)).alias("daily_revenue"),
        F.coalesce("avg_booking_value", F.lit(0.0)).alias("avg_booking_value"),
        F.coalesce("tickets_sold", F.lit(0)).alias("tickets_sold"),
        F.coalesce("booking_users", F.lit(0)).alias("booking_users")
    )
    # Derived KPIs
    .withColumn("conversion_rate",
        F.round(F.col("completed_bookings") / F.col("dau") * 100, 4)
    )
    .withColumn("revenue_per_user",
        F.round(F.col("daily_revenue") / F.col("dau"), 2)
    )
    .withColumn("sessions_per_user",
        F.round(F.col("daily_sessions") / F.col("dau"), 2)
    )
    .withColumn("gold_processed_at", F.current_timestamp())
)

(mgmt_summary.write
 .mode("overwrite")
 .option("overwriteSchema", "true")
 .saveAsTable(f"{GOLD}.management_summary")
)

spark.sql(f"ALTER TABLE {GOLD}.management_summary CLUSTER BY (event_date)")

print(f"Gold management_summary: {spark.table(f'{GOLD}.management_summary').count():,} rows")
display(spark.table(f"{GOLD}.management_summary").orderBy(F.desc("event_date")).limit(10))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. HLL Sketches for Flexible Distinct Counts
# MAGIC
# MAGIC **This addresses a key customer concern (Comment 6 from Nishant):**
# MAGIC > "I don't think this would cover all the dimensions to be used for GROUP BY.
# MAGIC > Alternatively, are we saying to have different tables for every GROUP BY condition?"
# MAGIC
# MAGIC **Solution:** HyperLogLog (HLL) Sketches
# MAGIC
# MAGIC Instead of storing a final `COUNT(DISTINCT)` (which can't be re-aggregated),
# MAGIC we store an **HLL Sketch** — a mathematical approximation of distinctness.
# MAGIC
# MAGIC ### Why HLL Sketches?
# MAGIC - **Composable:** Merge sketches across time windows or dimensions without re-scanning raw data
# MAGIC - **~99% accurate** with 10x-100x faster performance than `COUNT(DISTINCT)` on large datasets
# MAGIC - **Flexible:** One table with sketches grouped by 5-10 common dimensions lets users
# MAGIC   slice and dice by any combination
# MAGIC
# MAGIC ### When to use HLL vs exact counts:
# MAGIC | Use Case | Approach |
# MAGIC |----------|----------|
# MAGIC | Executive dashboards, product analytics | HLL Sketches (speed + flexibility) |
# MAGIC | Financial reporting, billing, compliance | Exact `COUNT(DISTINCT)` (100% accuracy required) |
# MAGIC
# MAGIC > **Per Nishant's reply:** "HLL sketches can work for data analysis/product use cases
# MAGIC > but actual financial analysis and business data requirement might need 100% accuracy."

# COMMAND ----------

# MAGIC %md
# MAGIC ### Create HLL Sketch Table

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Create a Gold table with HLL sketches for flexible distinct counting
# MAGIC -- Grouped by the most commonly used dimensions
# MAGIC CREATE OR REPLACE TABLE bms_demo.gold.user_sketches AS
# MAGIC SELECT
# MAGIC   event_date,
# MAGIC   event_name,
# MAGIC   channel,
# MAGIC   device_type,
# MAGIC   geo_city,
# MAGIC   platform,
# MAGIC   -- HLL sketch of user_id for composable distinct counting
# MAGIC   hll_sketch_agg(user_id) AS user_hll_sketch,
# MAGIC   -- Also store exact count for comparison
# MAGIC   COUNT(DISTINCT user_id) AS exact_unique_users,
# MAGIC   COUNT(*) AS event_count
# MAGIC FROM bms_demo.silver.web_events_clean
# MAGIC GROUP BY event_date, event_name, channel, device_type, geo_city, platform;

# COMMAND ----------

# MAGIC %sql
# MAGIC ALTER TABLE bms_demo.gold.user_sketches CLUSTER BY (event_date, event_name);

# COMMAND ----------

# MAGIC %md
# MAGIC ### Demo: Flexible GROUP BY with HLL Sketches
# MAGIC
# MAGIC Users can now group by **any combination** of the pre-computed dimensions.

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Example 1: Unique users by region (grouping across event, channel, device)
# MAGIC SELECT
# MAGIC   geo_city,
# MAGIC   hll_sketch_estimate(hll_sketch_agg(user_hll_sketch)) AS approx_unique_users,
# MAGIC   SUM(event_count) AS total_events
# MAGIC FROM bms_demo.gold.user_sketches
# MAGIC WHERE event_date BETWEEN '2024-01-01' AND '2024-03-31'
# MAGIC GROUP BY geo_city
# MAGIC ORDER BY approx_unique_users DESC;

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Example 2: Unique users by channel (grouping across everything else)
# MAGIC SELECT
# MAGIC   channel,
# MAGIC   hll_sketch_estimate(hll_sketch_agg(user_hll_sketch)) AS approx_unique_users,
# MAGIC   SUM(exact_unique_users) AS naive_sum_distinct  -- THIS IS WRONG (overcounts!)
# MAGIC FROM bms_demo.gold.user_sketches
# MAGIC WHERE event_date BETWEEN '2024-01-01' AND '2024-06-30'
# MAGIC GROUP BY channel
# MAGIC ORDER BY approx_unique_users DESC;

# COMMAND ----------

# MAGIC %md
# MAGIC > **Notice:** `approx_unique_users` (from HLL) is lower than `naive_sum_distinct` (sum of per-row counts).
# MAGIC > The HLL value is the **correct** approximation because it properly handles users who appear
# MAGIC > in multiple event names, devices, or cities.

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Example 3: Weekly unique users (composing daily sketches into weekly)
# MAGIC SELECT
# MAGIC   DATE_TRUNC('week', event_date) AS week_start,
# MAGIC   hll_sketch_estimate(hll_sketch_agg(user_hll_sketch)) AS weekly_unique_users,
# MAGIC   SUM(event_count) AS weekly_events
# MAGIC FROM bms_demo.gold.user_sketches
# MAGIC WHERE event_date BETWEEN '2024-01-01' AND '2024-12-31'
# MAGIC GROUP BY DATE_TRUNC('week', event_date)
# MAGIC ORDER BY week_start DESC
# MAGIC LIMIT 10;

# COMMAND ----------

# MAGIC %md
# MAGIC ### HLL Accuracy Comparison
# MAGIC
# MAGIC Let's compare HLL estimates with exact counts to validate accuracy.

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Compare HLL estimate vs exact COUNT(DISTINCT) for monthly totals
# MAGIC WITH hll_monthly AS (
# MAGIC   SELECT
# MAGIC     DATE_TRUNC('month', event_date) AS month_start,
# MAGIC     hll_sketch_estimate(hll_sketch_agg(user_hll_sketch)) AS hll_unique_users
# MAGIC   FROM bms_demo.gold.user_sketches
# MAGIC   GROUP BY DATE_TRUNC('month', event_date)
# MAGIC ),
# MAGIC exact_monthly AS (
# MAGIC   SELECT
# MAGIC     DATE_TRUNC('month', event_date) AS month_start,
# MAGIC     COUNT(DISTINCT user_id) AS exact_unique_users
# MAGIC   FROM bms_demo.silver.web_events_clean
# MAGIC   GROUP BY DATE_TRUNC('month', event_date)
# MAGIC )
# MAGIC SELECT
# MAGIC   h.month_start,
# MAGIC   CAST(h.hll_unique_users AS BIGINT) AS hll_estimate,
# MAGIC   e.exact_unique_users AS exact_count,
# MAGIC   ROUND(ABS(h.hll_unique_users - e.exact_unique_users) / e.exact_unique_users * 100, 2) AS error_pct
# MAGIC FROM hll_monthly h
# MAGIC JOIN exact_monthly e ON h.month_start = e.month_start
# MAGIC ORDER BY h.month_start DESC
# MAGIC LIMIT 12;

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Gold Layer Summary

# COMMAND ----------

print("=" * 70)
print("Gold Layer Summary")
print("=" * 70)
print(f"\n{'Table':<50} {'Rows':>12}")
print("-" * 70)

for table in ["daily_event_user_metrics", "daily_unique_users",
              "marketing_attribution", "management_summary", "user_sketches"]:
    fqn = f"{GOLD}.{table}"
    count = spark.table(fqn).count()
    print(f"  {fqn:<48} {count:>12,}")

print("\n" + "-" * 70)
print("Key features:")
print("  - Pre-aggregated metrics avoid sum-of-distincts errors")
print("  - HLL sketches enable flexible GROUP BY without full re-scan")
print("  - Star-like schema minimizes joins for BI tools")
print("  - Liquid Clustering on all tables for optimal query performance")
print("=" * 70)
