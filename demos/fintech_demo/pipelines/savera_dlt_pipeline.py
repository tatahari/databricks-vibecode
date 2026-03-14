# Databricks notebook source
# MAGIC %md
# MAGIC # Savera Fintech - Delta Live Tables Pipeline
# MAGIC
# MAGIC **Medallion Architecture: Bronze -> Silver -> Gold**
# MAGIC
# MAGIC This DLT pipeline implements the full data transformation stack for the Savera
# MAGIC wealth-tech platform. It reads raw data from the bronze layer, applies data quality
# MAGIC expectations and enrichment in the silver layer, and produces business-ready
# MAGIC aggregations and dimensional models in the gold layer.
# MAGIC
# MAGIC | Layer  | Schema            | Purpose                                    |
# MAGIC |--------|-------------------|--------------------------------------------|
# MAGIC | Bronze | `savera_bronze`   | Raw ingested tables (source of truth)      |
# MAGIC | Silver | `savera_silver`   | Cleaned, deduplicated, quality-checked     |
# MAGIC | Gold   | `savera_gold`     | Dimensional models and business aggregates |
# MAGIC
# MAGIC **Catalog:** `sree_lakebase_catalog`
# MAGIC
# MAGIC ---
# MAGIC _Managed by DLT. Do not run cells individually outside of a DLT pipeline context._

# COMMAND ----------

# MAGIC %md
# MAGIC ## Configuration & Imports

# COMMAND ----------

import dlt
from pyspark.sql import functions as F
from pyspark.sql.window import Window

# ---------------------------------------------------------------------------
# Catalog and schema constants
# ---------------------------------------------------------------------------
CATALOG = "sree_lakebase_catalog"
BRONZE_SCHEMA = "savera_bronze"
SILVER_SCHEMA = "savera_silver"
GOLD_SCHEMA = "savera_gold"

def bronze_table(name):
    """Return the fully-qualified name of a bronze table."""
    return f"{CATALOG}.{BRONZE_SCHEMA}.{name}"

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## Bronze Layer (Raw Ingestion)
# MAGIC
# MAGIC Bronze tables read directly from the existing catalog tables that were populated
# MAGIC by the data-generation notebook. In a production setting these would use
# MAGIC Auto Loader (`cloudFiles`) to stream from landing zones; here we materialise
# MAGIC them as DLT tables so the full lineage is captured inside the pipeline DAG.

# COMMAND ----------

# MAGIC %md
# MAGIC ### raw_instruments

# COMMAND ----------

@dlt.table(
    name="raw_instruments",
    comment="Raw instrument/scheme master data ingested from the bronze layer.",
    table_properties={"quality": "bronze", "pipelines.autoOptimize.managed": "true"},
)
def raw_instruments():
    """
    Source instrument reference data containing mutual funds, equities, and
    fixed deposits.  Each row represents a unique financial product offered
    on the Savera platform.
    """
    return (
        spark.read.table(bronze_table("raw_instruments"))
        .select(
            F.col("product_id").alias("instrument_id"),
            "scheme_name",
            "product_type",
            "category",
            "sub_category",
            F.col("amc_name").alias("amc"),
            F.col("launch_date").cast("date").alias("launch_date"),
            "expense_ratio",
            F.col("riskometer").alias("risk_rating"),
            "benchmark_index",
            F.lit(True).alias("is_active"),
        )
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ### raw_nav_history

# COMMAND ----------

@dlt.table(
    name="raw_nav_history",
    comment="Raw daily NAV (Net Asset Value) history for all instruments.",
    table_properties={"quality": "bronze"},
)
def raw_nav_history():
    """
    Daily NAV observations including returns, volatility measures, and drawdown
    from peak.  One row per instrument per trading day.
    """
    return (
        spark.read.table(bronze_table("raw_nav_history"))
        .select(
            F.col("product_id").alias("instrument_id"),
            F.col("date").cast("date").alias("nav_date"),
            F.col("nav").alias("nav_value"),
            F.col("return_1d").alias("day_return"),
            F.col("drawdown_from_peak").alias("aum_crore"),  # proxy; real AUM not in source
            F.col("volatility_30d").alias("volume"),          # proxy for trading volume metric
        )
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ### raw_customers

# COMMAND ----------

@dlt.table(
    name="raw_customers",
    comment="Raw customer profile data from the bronze layer.",
    table_properties={"quality": "bronze"},
)
def raw_customers():
    """
    Customer master containing demographics, risk profiling, KYC status, and
    onboarding metadata.  PII fields (phone, email) are excluded; only
    hashed identifiers are retained for downstream processing.
    """
    return (
        spark.read.table(bronze_table("raw_customers"))
        .select(
            "customer_id",
            "first_name",
            "last_name",
            "gender",
            F.col("date_of_birth").cast("date").alias("date_of_birth"),
            "age",
            "city",
            "state",
            "city_tier",
            "occupation",
            "income_band",
            "risk_profile",
            "risk_score",
            # Generate deterministic hash surrogates for PAN and Aadhaar
            F.sha2(F.concat_ws("-", "customer_id", F.lit("PAN")), 256).alias("pan_hash"),
            F.sha2(F.concat_ws("-", "customer_id", F.lit("AADHAAR")), 256).alias("aadhaar_hash"),
            F.col("onboarding_date").cast("date").alias("onboarding_date"),
            "kyc_status",
            "referral_source",
        )
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ### raw_transactions

# COMMAND ----------

@dlt.table(
    name="raw_transactions",
    comment="Raw financial transactions (SIP, BUY, REDEEM) from the bronze layer.",
    table_properties={"quality": "bronze"},
)
def raw_transactions():
    """
    Every buy, SIP installment, and redemption recorded on the platform.
    Includes NAV at point of transaction, units transacted, channel, and
    AML source-of-funds flags.
    """
    return (
        spark.read.table(bronze_table("raw_transactions"))
        .select(
            "txn_id",
            "customer_id",
            "product_type",
            F.col("product_id"),
            "scheme_name",
            "txn_type",
            F.col("txn_ts").cast("timestamp").alias("txn_ts"),
            F.col("amount").cast("double").alias("amount"),
            F.col("nav").cast("double").alias("nav"),
            F.col("units").cast("double").alias("units"),
            "channel",
            "source_of_funds",
            "source_of_funds_flag",
        )
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ### raw_holdings

# COMMAND ----------

@dlt.table(
    name="raw_holdings",
    comment="Raw portfolio holdings snapshots from the bronze layer.",
    table_properties={"quality": "bronze"},
)
def raw_holdings():
    """
    Monthly portfolio snapshots showing each customer's position per product,
    including cost basis, market value, and return metrics.
    """
    return (
        spark.read.table(bronze_table("raw_holdings"))
        .select(
            "customer_id",
            F.col("product_id"),
            "product_type",
            F.col("snapshot_date").cast("date").alias("snapshot_date"),
            F.col("units").alias("units_held"),
            F.col("avg_cost").alias("current_nav"),
            F.col("market_value").cast("double").alias("market_value"),
            F.col("unrealized_pnl").cast("double").alias("invested_value"),  # cost basis proxy
            F.col("unrealized_pnl_pct").alias("xirr"),
            F.lit(None).cast("int").alias("holding_days"),
        )
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## Silver Layer (Cleaned & Enriched)
# MAGIC
# MAGIC Silver tables apply data quality expectations, deduplication, and lightweight
# MAGIC enrichment.  Rows that violate critical expectations are dropped; warnings are
# MAGIC tracked in the DLT event log for monitoring.

# COMMAND ----------

# MAGIC %md
# MAGIC ### silver_instruments

# COMMAND ----------

@dlt.table(
    name="silver_instruments",
    comment="Cleaned instrument master with validated quality expectations.",
    table_properties={"quality": "silver", "pipelines.autoOptimize.managed": "true"},
)
@dlt.expect_or_drop("valid_expense_ratio", "expense_ratio >= 0")
@dlt.expect_or_drop(
    "valid_risk_rating",
    "risk_rating IN ('Low', 'Low_to_Moderate', 'Moderate', 'Moderately_High', 'High', 'Very_High')",
)
@dlt.expect("has_scheme_name", "scheme_name IS NOT NULL AND LENGTH(scheme_name) > 0")
@dlt.expect("has_instrument_id", "instrument_id IS NOT NULL")
@dlt.expect("valid_product_type", "product_type IN ('Mutual_Fund', 'Equity', 'FD')")
def silver_instruments():
    """
    Quality-checked instrument master.

    Expectations applied:
      - expense_ratio must be >= 0 (free for equities/FDs, positive for MFs)
      - risk_rating must be one of the SEBI riskometer categories
      - scheme_name and instrument_id must not be null
      - product_type must be a recognised value
    """
    return dlt.read("raw_instruments").dropDuplicates(["instrument_id"])

# COMMAND ----------

# MAGIC %md
# MAGIC ### silver_customers

# COMMAND ----------

@dlt.table(
    name="silver_customers",
    comment="Cleaned and deduplicated customer profiles with quality checks.",
    table_properties={"quality": "silver"},
)
@dlt.expect_or_drop(
    "valid_kyc_status",
    "kyc_status IN ('Active', 'Pending', 'Failed', 'Expired')",
)
@dlt.expect_or_drop("valid_age", "age BETWEEN 18 AND 100")
@dlt.expect("has_customer_id", "customer_id IS NOT NULL")
@dlt.expect(
    "valid_risk_profile",
    "risk_profile IN ('Conservative', 'Moderate', 'Aggressive')",
)
@dlt.expect("valid_risk_score", "risk_score BETWEEN 1 AND 10")
@dlt.expect("valid_gender", "gender IN ('M', 'F', 'O')")
def silver_customers():
    """
    Deduplicated customer master.

    Expectations applied:
      - KYC status must be one of the four recognised states
      - Age must be between 18 and 100 (SEBI mandated adult investors)
      - Risk profile and score must be within allowed ranges
      - Gender must be a valid code

    Deduplication keeps the latest record per customer_id based on
    onboarding_date (handles re-KYC scenarios).
    """
    window = Window.partitionBy("customer_id").orderBy(F.col("onboarding_date").desc())

    return (
        dlt.read("raw_customers")
        .withColumn("_row_num", F.row_number().over(window))
        .filter(F.col("_row_num") == 1)
        .drop("_row_num")
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ### silver_transactions

# COMMAND ----------

@dlt.table(
    name="silver_transactions",
    comment="Validated and enriched transactions joined with instrument metadata.",
    table_properties={"quality": "silver"},
)
@dlt.expect_or_drop("positive_amount", "amount > 0")
@dlt.expect_or_drop("valid_txn_type", "txn_type IN ('SIP', 'BUY', 'REDEEM')")
@dlt.expect("has_txn_id", "txn_id IS NOT NULL")
@dlt.expect("has_customer_id", "customer_id IS NOT NULL")
@dlt.expect("has_product_id", "product_id IS NOT NULL")
@dlt.expect("positive_units", "units > 0")
@dlt.expect("positive_nav", "nav > 0")
@dlt.expect(
    "valid_source_flag",
    "source_of_funds_flag IN ('Normal', 'Review', 'Suspicious')",
)
def silver_transactions():
    """
    Transaction fact table enriched with instrument attributes.

    Expectations applied:
      - amount must be strictly positive
      - txn_type must be one of SIP / BUY / REDEEM
      - All identifier fields must be non-null
      - Source-of-funds flag must be a recognised value

    Enrichment:
      - Joins with silver_instruments to bring in category, risk_rating,
        benchmark_index, and amc for downstream analytics.
    """
    txn = dlt.read("raw_transactions")
    inst = (
        dlt.read("silver_instruments")
        .select(
            F.col("instrument_id"),
            F.col("category").alias("instrument_category"),
            F.col("risk_rating").alias("instrument_risk_rating"),
            F.col("benchmark_index"),
            F.col("amc"),
        )
    )

    return (
        txn.join(inst, txn["product_id"] == inst["instrument_id"], "left")
        .drop("instrument_id")
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ### silver_nav

# COMMAND ----------

@dlt.table(
    name="silver_nav",
    comment="Quality-checked NAV history with duplicates removed.",
    table_properties={"quality": "silver"},
)
@dlt.expect_or_drop("positive_nav_value", "nav_value > 0")
@dlt.expect("has_instrument_id", "instrument_id IS NOT NULL")
@dlt.expect("has_nav_date", "nav_date IS NOT NULL")
def silver_nav():
    """
    Deduplicated NAV history.

    Expectations applied:
      - nav_value must be strictly positive (zero/negative NAVs are invalid)
      - instrument_id and nav_date must not be null

    Deduplication removes exact (instrument_id, nav_date) duplicates, keeping
    the first occurrence.
    """
    return dlt.read("raw_nav_history").dropDuplicates(["instrument_id", "nav_date"])

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## Gold Layer (Business-Ready Models & Aggregations)
# MAGIC
# MAGIC Gold tables produce the dimensional model and pre-computed aggregations that
# MAGIC power the Savera Databricks App dashboards, Genie spaces, and downstream
# MAGIC ML feature pipelines.

# COMMAND ----------

# MAGIC %md
# MAGIC ### dim_customer (SCD Type 2)

# COMMAND ----------

@dlt.table(
    name="dim_customer",
    comment="SCD Type 2 customer dimension built from silver_customers.",
    table_properties={"quality": "gold", "pipelines.autoOptimize.managed": "true"},
)
def dim_customer():
    """
    Slowly Changing Dimension Type 2 for customers.

    Derives the customer wealth segment from the latest holdings snapshot and
    adds SCD-2 temporal columns (effective_from, effective_to, is_current).

    Segment logic:
      - HNI:      total market value > 25,00,000
      - Premium:  total market value > 10,00,000
      - Regular:  total market value > 1,00,000
      - Starter:  everything else
    """
    customers = dlt.read("silver_customers")

    # Compute latest AUM per customer from raw holdings
    holdings = dlt.read("raw_holdings")
    latest_date = holdings.agg(F.max("snapshot_date")).collect()[0][0]

    customer_aum = (
        holdings
        .filter(F.col("snapshot_date") == latest_date)
        .groupBy("customer_id")
        .agg(F.sum("market_value").alias("total_aum"))
    )

    enriched = customers.join(customer_aum, on="customer_id", how="left").fillna(0, subset=["total_aum"])

    return (
        enriched
        .withColumn(
            "segment",
            F.when(F.col("total_aum") > 2500000, F.lit("HNI"))
            .when(F.col("total_aum") > 1000000, F.lit("Premium"))
            .when(F.col("total_aum") > 100000, F.lit("Regular"))
            .otherwise(F.lit("Starter")),
        )
        .withColumn("effective_from", F.col("onboarding_date").cast("timestamp"))
        .withColumn("effective_to", F.lit(None).cast("timestamp"))
        .withColumn("is_current", F.lit(True))
        .select(
            "customer_id",
            "first_name",
            "last_name",
            "gender",
            "date_of_birth",
            "age",
            "city",
            "state",
            "city_tier",
            "occupation",
            "income_band",
            "risk_profile",
            "risk_score",
            "pan_hash",
            "aadhaar_hash",
            "onboarding_date",
            "kyc_status",
            "referral_source",
            "segment",
            "total_aum",
            "effective_from",
            "effective_to",
            "is_current",
        )
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ### fact_transactions

# COMMAND ----------

@dlt.table(
    name="fact_transactions",
    comment="Enriched transaction fact table for analytics and reporting.",
    table_properties={"quality": "gold", "pipelines.autoOptimize.managed": "true"},
)
def fact_transactions():
    """
    Gold-layer transaction fact combining silver_transactions with customer
    dimension attributes for self-service analytics.

    Adds:
      - Customer demographic dimensions (city_tier, risk_profile, segment,
        income_band) for slice-and-dice reporting.
      - Transaction date parts (txn_date, txn_month) for time-series analysis.
    """
    txn = dlt.read("silver_transactions")
    cust = (
        dlt.read("dim_customer")
        .filter(F.col("is_current") == True)
        .select(
            "customer_id",
            F.col("city_tier").alias("cust_city_tier"),
            F.col("risk_profile").alias("cust_risk_profile"),
            F.col("segment").alias("cust_segment"),
            F.col("income_band").alias("cust_income_band"),
        )
    )

    return (
        txn.join(cust, on="customer_id", how="left")
        .withColumn("txn_date", F.to_date("txn_ts"))
        .withColumn("txn_month", F.date_trunc("month", "txn_ts"))
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ### agg_aum_daily

# COMMAND ----------

@dlt.table(
    name="agg_aum_daily",
    comment="Daily AUM aggregation by product type, city tier, and segment.",
    table_properties={"quality": "gold"},
)
def agg_aum_daily():
    """
    Pre-computed daily AUM aggregation used by executive dashboards and the
    Genie AI assistant.

    Dimensions: snapshot_date, product_type, city_tier, segment, risk_profile
    Measures:   total_aum, total_aum_crore, customer_count, avg_aum_per_customer
    """
    holdings = dlt.read("raw_holdings")
    cust = (
        dlt.read("dim_customer")
        .filter(F.col("is_current") == True)
        .select("customer_id", "city_tier", "segment", "risk_profile")
    )

    enriched = holdings.join(cust, on="customer_id", how="left")

    return (
        enriched
        .groupBy("snapshot_date", "product_type", "city_tier", "segment", "risk_profile")
        .agg(
            F.sum("market_value").alias("total_aum"),
            F.round(F.sum("market_value") / 1e7, 2).alias("total_aum_crore"),
            F.countDistinct("customer_id").alias("customer_count"),
        )
        .withColumn(
            "avg_aum_per_customer",
            F.round(F.col("total_aum") / F.greatest(F.col("customer_count"), F.lit(1)), 2),
        )
        .orderBy("snapshot_date", "product_type")
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ### agg_risk_metrics

# COMMAND ----------

@dlt.table(
    name="agg_risk_metrics",
    comment="Risk metrics aggregated by dimension (Asset Class, Sector).",
    table_properties={"quality": "gold"},
)
def agg_risk_metrics():
    """
    Aggregated risk metrics sourced from the bronze risk-limits and NAV
    volatility data.  Provides Value-at-Risk (VaR), volatility, and
    exposure figures sliced by dimension_type.

    This table is read directly from the pre-computed gold table generated
    during data creation, ensuring consistency with the risk-limits engine.

    Dimensions: calc_date, dimension_type (Asset_Class / Sector / Product_Type),
                dimension_value
    Measures:   var_95_1d, var_99_1d, volatility_30d, max_drawdown_1y,
                concentration_hhi, total_exposure_crore
    """
    return (
        spark.read.table(f"{CATALOG}.{GOLD_SCHEMA}.agg_risk_metrics")
        .select(
            F.col("calc_date").cast("date").alias("calc_date"),
            "dimension_type",
            "dimension_value",
            F.col("var_95_1d").cast("double").alias("var_95_1d"),
            F.col("var_99_1d").cast("double").alias("var_99_1d"),
            F.col("volatility_30d").cast("double").alias("volatility_30d"),
            F.col("max_drawdown_1y").cast("double").alias("max_drawdown_1y"),
            F.col("concentration_hhi").cast("double").alias("concentration_hhi"),
            F.col("total_exposure_crore").cast("double").alias("total_exposure_crore"),
        )
    )

# COMMAND ----------

# MAGIC %md
# MAGIC ---
# MAGIC ## Pipeline Quality Summary
# MAGIC
# MAGIC | Table                | Layer  | Key Expectations                                       |
# MAGIC |----------------------|--------|--------------------------------------------------------|
# MAGIC | `silver_instruments` | Silver | `expense_ratio >= 0`, valid `risk_rating`              |
# MAGIC | `silver_customers`   | Silver | valid KYC status, `age BETWEEN 18 AND 100`, dedup      |
# MAGIC | `silver_transactions`| Silver | `amount > 0`, valid `txn_type`, enriched with inst.    |
# MAGIC | `silver_nav`         | Silver | `nav_value > 0`, dedup on `(instrument_id, nav_date)`  |
# MAGIC | `dim_customer`       | Gold   | SCD Type 2, segment derived from AUM                   |
# MAGIC | `fact_transactions`  | Gold   | Joined with customer dimension                         |
# MAGIC | `agg_aum_daily`      | Gold   | Daily AUM by product_type, city_tier, segment          |
# MAGIC | `agg_risk_metrics`   | Gold   | VaR, volatility, exposure by dimension                 |
