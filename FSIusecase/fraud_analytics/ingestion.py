"""
Data model & ingestion for fraud analytics.
- Creates Delta tables for raw and cleaned layers (catalog snair, schema snairlearn).
- Provides sample data generation for local or small-dataset runs.
Idiomatic for Databricks: use SparkSession from context; supports UC and path-based Delta.
"""

from datetime import datetime, timedelta
from typing import Optional

from pyspark.sql import SparkSession, DataFrame

from fraud_analytics.config import (
    CATALOG,
    SCHEMA,
    DELTA_BASE_PATH,
    RAW_TABLES,
    CLEAN_TABLES,
    get_raw_table_name,
    get_clean_table_name,
    get_delta_path,
)
from fraud_analytics.schemas import (
    get_raw_schema,
    get_clean_schema,
)


# --- Catalog & schema setup (Databricks Unity Catalog)
def ensure_catalog_and_schema(spark: SparkSession) -> None:
    """
    Create catalog and schema if they do not exist.
    On Databricks with UC enabled, use this before creating tables.
    Local Spark may not support CREATE CATALOG; catch and skip if so.
    """
    try:
        spark.sql(f"CREATE CATALOG IF NOT EXISTS {CATALOG}")
    except Exception:
        pass  # e.g. Spark without UC
    try:
        spark.sql(f"CREATE SCHEMA IF NOT EXISTS {CATALOG}.{SCHEMA}")
    except Exception:
        spark.sql(f"CREATE DATABASE IF NOT EXISTS {CATALOG}.{SCHEMA}")


def create_raw_delta_tables(spark: SparkSession, use_path: bool = False) -> None:
    """
    Create Delta tables for the raw layer.
    If use_path=True and DELTA_BASE_PATH is set, write to paths; else use UC table names.
    """
    ensure_catalog_and_schema(spark)
    for entity in RAW_TABLES:
        schema = get_raw_schema(entity)
        full_name = get_raw_table_name(entity)
        path = get_delta_path(entity, layer="raw") if use_path else None
        _create_delta_table(spark, full_name, schema, path)


def create_cleaned_delta_tables(spark: SparkSession, use_path: bool = False) -> None:
    """
    Create Delta tables for the cleaned layer.
    Transactions table includes is_fraud column for labeling.
    """
    ensure_catalog_and_schema(spark)
    for entity in CLEAN_TABLES:
        schema = get_clean_schema(entity)
        full_name = get_clean_table_name(entity)
        path = get_delta_path(entity, layer="clean") if use_path else None
        _create_delta_table(spark, full_name, schema, path)


def _create_delta_table(
    spark: SparkSession,
    full_name: str,
    schema,
    path: Optional[str] = None,
) -> None:
    """Create a Delta table by name (UC) or at path. Reuses existing table if present."""
    if path and DELTA_BASE_PATH:
        # Path-based: write empty DataFrame with schema so table is created
        empty = spark.createDataFrame([], schema)
        empty.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(path)
        return
    # Unity Catalog: DDL
    cols = ", ".join(
        f"`{f.name}` {_spark_type_name(f.dataType)}" for f in schema.fields
    )
    spark.sql(
        f"CREATE TABLE IF NOT EXISTS {full_name} ({cols}) USING DELTA"
    )


def _spark_type_name(dt) -> str:
    """Simple mapping to SQL type name for DDL."""
    from pyspark.sql.types import (
        StringType,
        LongType,
        IntegerType,
        DoubleType,
        TimestampType,
        BooleanType,
        DecimalType,
    )
    if type(dt) == StringType:
        return "STRING"
    if type(dt) == LongType:
        return "BIGINT"
    if type(dt) == IntegerType:
        return "INT"
    if type(dt) == DoubleType:
        return "DOUBLE"
    if type(dt) == TimestampType:
        return "TIMESTAMP"
    if type(dt) == BooleanType:
        return "BOOLEAN"
    if type(dt) == DecimalType:
        return "DECIMAL(18,2)"
    return "STRING"


# --- Sample data generation (for local or small-dataset runs)
def generate_sample_customers(spark: SparkSession, n: int = 100) -> DataFrame:
    """Generate sample customer records with home branch coordinates."""
    from pyspark.sql.types import StructType, StructField, StringType, DoubleType, TimestampType

    schema = get_raw_schema("customers")
    rows = []
    base_ts = datetime(2020, 1, 1)
    for i in range(n):
        rows.append(
            (
                f"cust_{i:05d}",
                f"branch_{i % 20:03d}",
                40.0 + (i % 10) * 0.5,
                -74.0 - (i % 5) * 0.3,
                base_ts + timedelta(days=i % 365),
                ["retail", "premium", "business"][i % 3],
                datetime.utcnow(),
            )
        )
    return spark.createDataFrame(rows, schema=schema)


def generate_sample_cards(spark: SparkSession, customer_ids: list, n_per_customer: int = 2) -> DataFrame:
    """Generate sample card records linked to customers."""
    schema = get_raw_schema("cards")
    rows = []
    base_ts = datetime(2021, 1, 1)
    card_idx = 0
    for cid in customer_ids:
        for _ in range(n_per_customer):
            rows.append(
                (
                    f"card_{card_idx:06d}",
                    cid,
                    ["debit", "credit"][card_idx % 2],
                    base_ts + timedelta(days=card_idx % 400),
                    datetime.utcnow(),
                )
            )
            card_idx += 1
    return spark.createDataFrame(rows, schema=schema)


def generate_sample_devices(spark: SparkSession, customer_ids: list) -> DataFrame:
    """Generate sample device records."""
    schema = get_raw_schema("devices")
    rows = []
    base_ts = datetime(2022, 1, 1)
    for i, cid in enumerate(customer_ids):
        for j in range(2):  # e.g. 2 devices per customer
            dev_id = f"dev_{i:05d}_{j}"
            rows.append(
                (
                    dev_id,
                    cid,
                    ["mobile", "browser", "tablet"][(i + j) % 3],
                    base_ts + timedelta(days=(i + j) % 200),
                    datetime.utcnow(),
                )
            )
    return spark.createDataFrame(rows, schema=schema)


def generate_sample_merchants(spark: SparkSession, n: int = 500) -> DataFrame:
    """Generate sample merchants with a historical_fraud_rate for risk scoring."""
    schema = get_raw_schema("merchants")
    rows = []
    for i in range(n):
        # Skew fraud rate so some merchants are riskier
        fraud_rate = 0.01 + (i % 20) * 0.004  # ~0.01 to ~0.08
        rows.append(
            (
                f"merchant_{i:05d}",
                f"Merchant_{i}",
                f"{(5411 + i % 100):04d}",  # MCC-like
                ["US", "GB", "CA", "IN"][i % 4],
                round(fraud_rate, 4),
                datetime.utcnow(),
            )
        )
    return spark.createDataFrame(rows, schema=schema)


def generate_sample_transactions(
    spark: SparkSession,
    n: int = 5000,
    customer_ids: Optional[list] = None,
    card_ids: Optional[list] = None,
    device_ids: Optional[list] = None,
    merchant_ids: Optional[list] = None,
    start_ts: Optional[datetime] = None,
    end_ts: Optional[datetime] = None,
    fraud_fraction: float = 0.02,
) -> DataFrame:
    """
    Generate sample transaction records with optional is_fraud label.
    If reference lists are not provided, generates minimal IDs for a small dataset.
    """
    import random
    schema_raw = get_raw_schema("transactions")
    schema_clean = get_clean_schema("transactions")

    if start_ts is None:
        start_ts = datetime.utcnow() - timedelta(days=30)
    if end_ts is None:
        end_ts = datetime.utcnow()

    customer_ids = customer_ids or [f"cust_{i:05d}" for i in range(50)]
    card_ids = card_ids or [f"card_{i:06d}" for i in range(100)]
    device_ids = device_ids or [f"dev_{i:05d}_0" for i in range(50)]
    merchant_ids = merchant_ids or [f"merchant_{i:05d}" for i in range(200)]

    rows = []
    for i in range(n):
        delta_sec = (end_ts - start_ts).total_seconds()
        ts = start_ts + timedelta(seconds=random.uniform(0, delta_sec))
        cid = random.choice(customer_ids)
        card_id = random.choice([c for c in card_ids if c.startswith("card_")])
        dev_id = random.choice(device_ids)
        mid = random.choice(merchant_ids)
        amount = round(random.uniform(5.0, 2500.0), 2)
        is_fraud = 1 if random.random() < fraud_fraction else 0
        # Optional: make fraud amount distribution different
        if is_fraud:
            amount = round(random.uniform(100.0, 5000.0), 2)
        lat = 40.0 + random.uniform(-5, 5)
        lon = -74.0 + random.uniform(-10, 10)
        rows.append(
            (
                f"txn_{i:08d}",
                cid,
                card_id,
                dev_id,
                mid,
                amount,
                "USD",
                ts,
                f"192.168.{i % 255}.{i % 253 + 1}",
                "US",
                "Unknown",
                lat,
                lon,
                f"{(5411 + i % 100):04d}",
                ["POS", "online", "ATM"][i % 3],
                datetime.utcnow(),
                is_fraud,
            )
        )
    return spark.createDataFrame(rows, schema=schema_clean)


def write_sample_data_to_delta(
    spark: SparkSession,
    output_layer: str = "both",
    n_customers: int = 100,
    n_transactions: int = 5000,
    use_path: bool = False,
) -> None:
    """
    Generate and write sample data to raw and/or cleaned Delta tables.
    output_layer: "raw", "clean", or "both".
    """
    # Reference data (small)
    customers_df = generate_sample_customers(spark, n=n_customers)
    customer_ids = [r["customer_id"] for r in customers_df.collect()]
    cards_df = generate_sample_cards(spark, customer_ids, n_per_customer=2)
    card_ids = [r["card_id"] for r in cards_df.collect()]
    devices_df = generate_sample_devices(spark, customer_ids)
    device_ids = [r["device_id"] for r in devices_df.collect()]
    merchants_df = generate_sample_merchants(spark, n=500)
    merchant_ids = [r["merchant_id"] for r in merchants_df.collect()]

    transactions_df = generate_sample_transactions(
        spark,
        n=n_transactions,
        customer_ids=customer_ids,
        card_ids=card_ids,
        device_ids=device_ids,
        merchant_ids=merchant_ids,
        fraud_fraction=0.02,
    )

    def write_raw():
        if use_path:
            _write_to_path(customers_df, "customers", "raw")
            _write_to_path(cards_df, "cards", "raw")
            _write_to_path(devices_df, "devices", "raw")
            _write_to_path(merchants_df, "merchants", "raw")
            _write_to_path(transactions_df.drop("is_fraud"), "transactions", "raw")
        else:
            customers_df.write.format("delta").mode("overwrite").saveAsTable(get_raw_table_name("customers"))
            cards_df.write.format("delta").mode("overwrite").saveAsTable(get_raw_table_name("cards"))
            devices_df.write.format("delta").mode("overwrite").saveAsTable(get_raw_table_name("devices"))
            merchants_df.write.format("delta").mode("overwrite").saveAsTable(get_raw_table_name("merchants"))
            transactions_df.drop("is_fraud").write.format("delta").mode("overwrite").saveAsTable(get_raw_table_name("transactions"))

    def write_clean():
        if use_path:
            _write_to_path(customers_df, "customers", "clean")
            _write_to_path(cards_df, "cards", "clean")
            _write_to_path(devices_df, "devices", "clean")
            _write_to_path(merchants_df, "merchants", "clean")
            _write_to_path(transactions_df, "transactions", "clean")
        else:
            customers_df.write.format("delta").mode("overwrite").saveAsTable(get_clean_table_name("customers"))
            cards_df.write.format("delta").mode("overwrite").saveAsTable(get_clean_table_name("cards"))
            devices_df.write.format("delta").mode("overwrite").saveAsTable(get_clean_table_name("devices"))
            merchants_df.write.format("delta").mode("overwrite").saveAsTable(get_clean_table_name("merchants"))
            transactions_df.write.format("delta").mode("overwrite").saveAsTable(get_clean_table_name("transactions"))

    if output_layer == "raw":
        write_raw()
    elif output_layer == "clean":
        write_clean()
    else:
        write_raw()
        write_clean()


def _write_to_path(df: DataFrame, entity: str, layer: str) -> None:
    """Helper to write DataFrame to path when DELTA_BASE_PATH is set."""
    path = get_delta_path(entity, layer)
    if path:
        df.write.format("delta").mode("overwrite").option("overwriteSchema", "true").save(path)
