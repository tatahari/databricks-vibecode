# Databricks notebook source
# MAGIC %md
# MAGIC # 03 - Silver Layer: Cleaned, Conformed, Analytics-Ready
# MAGIC
# MAGIC **Purpose:** Demonstrate the Silver layer transformation from raw Bronze data.
# MAGIC
# MAGIC ## Silver Layer Principles
# MAGIC - **Standardize** types, naming conventions, and timezones
# MAGIC - **Deduplicate** records and validate data quality
# MAGIC - **Derive unified keys** (user_id, session_id)
# MAGIC - **Sessionize** behavioral data for funnel/journey analysis
# MAGIC - **Optimize** for read performance using Liquid Clustering
# MAGIC - **Exclude PII** so downstream MVs can use incremental refresh
# MAGIC
# MAGIC ## Tables Created
# MAGIC | Table | Grain | Purpose |
# MAGIC |-------|-------|---------|
# MAGIC | `silver.user_dim` | One row per user | Unified user dimension (no PII) |
# MAGIC | `silver.web_events_clean` | One row per event | Cleaned, deduped behavioral events |
# MAGIC | `silver.sessions` | One row per session | Sessionized behavior with entry/exit pages |
# MAGIC | `silver.transactions_clean` | One row per transaction | Clean transactions with surrogate keys |
# MAGIC
# MAGIC > **Key Discussion Point (Comment 7):** Nishant noted that Bronze already ensures unique grain
# MAGIC > via unique column combinations. Silver goes further: it enforces clean schemas, optimizes
# MAGIC > read performance, and calculates derived metrics (session durations, sequences).

# COMMAND ----------

# MAGIC %run ./00_config

# COMMAND ----------

import pyspark.sql.functions as F
import pyspark.sql.types as T
from pyspark.sql.window import Window

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. User Dimension (Silver)
# MAGIC
# MAGIC Creates a unified user dimension from multiple source systems.
# MAGIC **PII is excluded** — only surrogate keys and non-sensitive attributes.
# MAGIC
# MAGIC > **Pattern A in action:** Secure Bronze retains PII with masks.
# MAGIC > Silver `user_dim` has no PII, enabling incremental refresh on downstream MVs.

# COMMAND ----------

users_bronze = spark.table(f"{BRONZE}.user_raw")

user_dim = (
    users_bronze
    # Exclude PII columns - this is the key to enabling incremental MV refresh
    .select(
        "user_id",
        F.to_date("registration_date").alias("registration_date"),
        "account_status",
        "subscription_tier",
        "preferred_language",
        "city",
        "country",
        "device_type",
        "source_system",
        F.to_timestamp("created_at").alias("created_at"),
        F.to_timestamp("updated_at").alias("updated_at")
    )
    # Deduplicate: keep the latest record per user
    .withColumn(
        "row_num",
        F.row_number().over(
            Window.partitionBy("user_id").orderBy(F.desc("updated_at"))
        )
    )
    .filter(F.col("row_num") == 1)
    .drop("row_num")
    # Derive registration year/month for analysis
    .withColumn("registration_year", F.year("registration_date"))
    .withColumn("registration_month", F.month("registration_date"))
    # Add processing metadata
    .withColumn("silver_processed_at", F.current_timestamp())
)

# Write with Liquid Clustering
(user_dim.write
 .mode("overwrite")
 .option("overwriteSchema", "true")
 .saveAsTable(f"{SILVER}.user_dim")
)

spark.sql(f"ALTER TABLE {SILVER}.user_dim CLUSTER BY (user_id)")
spark.sql(f"ALTER TABLE {SILVER}.user_dim SET TBLPROPERTIES ('delta.enableRowTracking' = 'true')")

print(f"Silver user_dim: {spark.table(f'{SILVER}.user_dim').count():,} rows")
display(spark.table(f"{SILVER}.user_dim").limit(5))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Web Events Clean (Silver)
# MAGIC
# MAGIC Cleans and standardizes the behavioral event data.
# MAGIC - Removes duplicate events
# MAGIC - Standardizes column types
# MAGIC - Drops PII columns (ip_address, user_agent)
# MAGIC - Validates event names and channels

# COMMAND ----------

events_bronze = spark.table(f"{BRONZE}.web_events_raw")

# Define valid event names for data quality
valid_events = [
    "page_view", "search", "event_detail_view", "seat_selection",
    "add_to_cart", "begin_checkout", "purchase_complete",
    "login", "signup", "filter_applied", "sort_applied",
    "share_event", "add_to_wishlist", "review_submit",
    "notification_click", "app_install", "app_open",
    "banner_click", "offer_viewed"
]

valid_channels = [
    "organic_search", "direct", "paid_search", "social_media",
    "email_campaign", "push_notification", "referral", "display_ads"
]

events_clean = (
    events_bronze
    # Exclude PII/masked columns — critical for incremental refresh
    .select(
        "event_id",
        F.col("event_ts").cast("timestamp").alias("event_ts"),
        F.col("event_date").cast("date").alias("event_date"),
        "user_id",
        "session_id",
        F.lower(F.trim("event_name")).alias("event_name"),
        "page_url",
        "referrer_url",
        F.lower(F.trim("device_type")).alias("device_type"),
        F.lower(F.trim("channel")).alias("channel"),
        "geo_country",
        "geo_city",
        F.lower(F.trim("platform")).alias("platform"),
        "ga_client_id"
        # NOT selecting: ip_address, user_agent, screen_resolution (PII/noise)
    )
    # Validate event names
    .filter(F.col("event_name").isin(valid_events))
    # Validate channels
    .filter(F.col("channel").isin(valid_channels))
    # Deduplicate by event_id
    .dropDuplicates(["event_id"])
    # Derive useful columns
    .withColumn("event_hour", F.hour("event_ts"))
    .withColumn("event_day_of_week", F.dayofweek("event_ts"))
    .withColumn("is_weekend", F.when(F.dayofweek("event_ts").isin(1, 7), True).otherwise(False))
    # Add processing metadata
    .withColumn("silver_processed_at", F.current_timestamp())
)

# Write with Liquid Clustering
(events_clean.write
 .mode("overwrite")
 .option("overwriteSchema", "true")
 .saveAsTable(f"{SILVER}.web_events_clean")
)

spark.sql(f"ALTER TABLE {SILVER}.web_events_clean CLUSTER BY (event_date, user_id)")
spark.sql(f"ALTER TABLE {SILVER}.web_events_clean SET TBLPROPERTIES ('delta.enableRowTracking' = 'true')")

print(f"Silver web_events_clean: {spark.table(f'{SILVER}.web_events_clean').count():,} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ### Data Quality Report

# COMMAND ----------

events_silver = spark.table(f"{SILVER}.web_events_clean")
events_raw = spark.table(f"{BRONZE}.web_events_raw")

raw_count = events_raw.count()
silver_count = events_silver.count()
dedup_removed = raw_count - silver_count

print(f"Bronze events:  {raw_count:>12,}")
print(f"Silver events:  {silver_count:>12,}")
print(f"Removed (dedup/invalid): {dedup_removed:>7,}")
print(f"Columns reduced: {len(events_raw.columns)} → {len(events_silver.columns)}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Sessions Table (Silver)
# MAGIC
# MAGIC Sessionization is a **key Silver-layer transformation** that BMS doesn't have today.
# MAGIC
# MAGIC We apply a 30-minute inactivity timeout to group events into sessions,
# MAGIC then compute session-level metrics (duration, pages, entry/exit).
# MAGIC
# MAGIC This enables funnel analysis and user journey reporting.

# COMMAND ----------

events_for_sessions = spark.table(f"{SILVER}.web_events_clean")

# Step 1: Identify session boundaries using 30-min inactivity timeout
window_user = Window.partitionBy("user_id").orderBy("event_ts")

events_with_gaps = (
    events_for_sessions
    .withColumn("prev_event_ts", F.lag("event_ts").over(window_user))
    .withColumn(
        "gap_minutes",
        (F.unix_timestamp("event_ts") - F.unix_timestamp("prev_event_ts")) / 60
    )
    .withColumn(
        "new_session",
        F.when(
            (F.col("gap_minutes") > SESSION_TIMEOUT_MINUTES) | F.col("prev_event_ts").isNull(),
            1
        ).otherwise(0)
    )
    .withColumn(
        "computed_session_id",
        F.concat(
            F.lit("SES_"),
            F.sha2(
                F.concat(
                    "user_id",
                    F.sum("new_session").over(window_user.rowsBetween(Window.unboundedPreceding, 0)).cast("string")
                ),
                256
            ).substr(1, 16)
        )
    )
)

# Step 2: Aggregate to session grain
sessions = (
    events_with_gaps
    .groupBy("computed_session_id", "user_id")
    .agg(
        F.min("event_ts").alias("session_start"),
        F.max("event_ts").alias("session_end"),
        F.min("event_date").alias("session_date"),
        F.count("*").alias("events_in_session"),
        F.first("channel").alias("channel"),
        F.first("device_type").alias("device_type"),
        F.first("platform").alias("platform"),
        F.first("geo_city").alias("geo_city"),
        F.first("page_url").alias("entry_page"),
        F.last("page_url").alias("exit_page"),
        # Funnel indicators
        F.max(F.when(F.col("event_name") == "purchase_complete", 1).otherwise(0)).alias("has_purchase"),
        F.max(F.when(F.col("event_name") == "add_to_cart", 1).otherwise(0)).alias("has_add_to_cart"),
        F.max(F.when(F.col("event_name") == "begin_checkout", 1).otherwise(0)).alias("has_checkout"),
        F.collect_set("event_name").alias("event_names_in_session")
    )
    .withColumn(
        "session_duration_seconds",
        F.unix_timestamp("session_end") - F.unix_timestamp("session_start")
    )
    .withColumn(
        "session_duration_minutes",
        F.round(F.col("session_duration_seconds") / 60, 2)
    )
    .withColumn("silver_processed_at", F.current_timestamp())
    .withColumnRenamed("computed_session_id", "session_id")
)

# Write sessions table
(sessions.write
 .mode("overwrite")
 .option("overwriteSchema", "true")
 .saveAsTable(f"{SILVER}.sessions")
)

spark.sql(f"ALTER TABLE {SILVER}.sessions CLUSTER BY (session_date, user_id)")
spark.sql(f"ALTER TABLE {SILVER}.sessions SET TBLPROPERTIES ('delta.enableRowTracking' = 'true')")

print(f"Silver sessions: {spark.table(f'{SILVER}.sessions').count():,} sessions")
display(spark.table(f"{SILVER}.sessions").limit(5))

# COMMAND ----------

# MAGIC %md
# MAGIC ### Session Distribution Analysis

# COMMAND ----------

display(
    spark.table(f"{SILVER}.sessions")
    .select(
        F.round(F.avg("session_duration_minutes"), 2).alias("avg_duration_min"),
        F.round(F.avg("events_in_session"), 2).alias("avg_events_per_session"),
        F.sum("has_purchase").alias("purchase_sessions"),
        F.sum("has_add_to_cart").alias("cart_sessions"),
        F.count("*").alias("total_sessions"),
        F.countDistinct("user_id").alias("unique_users_with_sessions")
    )
)

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Transactions Clean (Silver)
# MAGIC
# MAGIC Clean transaction data with surrogate keys replacing PII.

# COMMAND ----------

txn_bronze = spark.table(f"{BRONZE}.txn_raw")

txn_clean = (
    txn_bronze
    .select(
        "txn_id",
        "user_id",
        F.col("txn_date").cast("date").alias("txn_date"),
        F.col("txn_timestamp").cast("timestamp").alias("txn_timestamp"),
        F.col("txn_amount").cast("double").alias("txn_amount"),
        "currency",
        "payment_method",
        "num_tickets",
        "event_category",
        "event_name",
        "venue_name",
        "venue_id",
        "city",
        "txn_status",
        "coupon_code",
        # Replace PII email with surrogate key for joins
        F.sha2(F.concat(F.col("email"), F.lit("bms-demo-salt")), 256).alias("email_surrogate_key")
        # NOT selecting: email (PII)
    )
    # Deduplicate
    .dropDuplicates(["txn_id"])
    # Validate
    .filter(F.col("txn_amount") > 0)
    .filter(F.col("txn_status").isin("completed", "refunded", "cancelled"))
    # Derive
    .withColumn("txn_year", F.year("txn_date"))
    .withColumn("txn_month", F.month("txn_date"))
    .withColumn("txn_day_of_week", F.dayofweek("txn_date"))
    .withColumn("is_refunded", F.when(F.col("txn_status") == "refunded", True).otherwise(False))
    .withColumn("net_revenue", F.when(F.col("txn_status") == "completed", F.col("txn_amount")).otherwise(0))
    .withColumn("silver_processed_at", F.current_timestamp())
)

(txn_clean.write
 .mode("overwrite")
 .option("overwriteSchema", "true")
 .saveAsTable(f"{SILVER}.transactions_clean")
)

spark.sql(f"ALTER TABLE {SILVER}.transactions_clean CLUSTER BY (txn_date, user_id)")
spark.sql(f"ALTER TABLE {SILVER}.transactions_clean SET TBLPROPERTIES ('delta.enableRowTracking' = 'true')")

print(f"Silver transactions_clean: {spark.table(f'{SILVER}.transactions_clean').count():,} rows")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Silver Layer Summary

# COMMAND ----------

print("=" * 70)
print("Silver Layer Summary")
print("=" * 70)
print(f"\n{'Table':<45} {'Rows':>12} {'Columns':>8}")
print("-" * 70)

for table in ["user_dim", "web_events_clean", "sessions", "transactions_clean"]:
    fqn = f"{SILVER}.{table}"
    df = spark.table(fqn)
    print(f"  {fqn:<43} {df.count():>12,} {len(df.columns):>8}")

print("\n" + "-" * 70)
print("Key transformations applied:")
print("  - PII columns excluded (email, phone, ip_address)")
print("  - Data deduplicated by primary keys")
print("  - Types standardized, values validated")
print("  - Sessions derived with 30-min inactivity timeout")
print("  - Surrogate keys created for PII join columns")
print("  - Liquid Clustering applied to all tables")
print("  - Row tracking enabled for incremental MV refresh")
print("=" * 70)
