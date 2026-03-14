"""
Spark StructType schemas for fraud analytics entities.
Use these for reading, writing, and creating Delta tables in catalog snair, schema snairlearn.
"""

from pyspark.sql.types import (
    StructType,
    StructField,
    StringType,
    LongType,
    IntegerType,
    DoubleType,
    DecimalType,
    TimestampType,
    BooleanType,
)

# --- Transactions (core fact table for fraud detection)
TRANSACTIONS_RAW_SCHEMA = StructType(
    [
        StructField("transaction_id", StringType(), False),
        StructField("customer_id", StringType(), False),
        StructField("card_id", StringType(), False),
        StructField("device_id", StringType(), True),
        StructField("merchant_id", StringType(), False),
        StructField("amount", DoubleType(), False),
        StructField("currency", StringType(), True),
        StructField("transaction_ts", TimestampType(), False),
        StructField("ip_address", StringType(), True),
        StructField("country_code", StringType(), True),
        StructField("city", StringType(), True),
        StructField("latitude", DoubleType(), True),
        StructField("longitude", DoubleType(), True),
        StructField("mcc", StringType(), True),  # Merchant category code
        StructField("channel", StringType(), True),  # e.g. POS, ATM, online
        StructField("ingestion_ts", TimestampType(), True),
    ]
)

# Cleaned transactions: same structure, plus optional is_fraud for training
TRANSACTIONS_CLEAN_SCHEMA = StructType(
    list(TRANSACTIONS_RAW_SCHEMA.fields)
    + [
        StructField("is_fraud", IntegerType(), True),  # 0/1 label; null for inference
    ]
)

# --- Customers (dimension)
CUSTOMERS_RAW_SCHEMA = StructType(
    [
        StructField("customer_id", StringType(), False),
        StructField("home_branch_id", StringType(), True),
        StructField("home_branch_lat", DoubleType(), True),
        StructField("home_branch_lon", DoubleType(), True),
        StructField("customer_since_ts", TimestampType(), True),
        StructField("segment", StringType(), True),  # e.g. retail, premium
        StructField("ingestion_ts", TimestampType(), True),
    ]
)
CUSTOMERS_CLEAN_SCHEMA = StructType(CUSTOMERS_RAW_SCHEMA.fields)

# --- Cards (dimension)
CARDS_RAW_SCHEMA = StructType(
    [
        StructField("card_id", StringType(), False),
        StructField("customer_id", StringType(), False),
        StructField("card_type", StringType(), True),  # debit, credit
        StructField("issue_ts", TimestampType(), True),
        StructField("ingestion_ts", TimestampType(), True),
    ]
)
CARDS_CLEAN_SCHEMA = StructType(CARDS_RAW_SCHEMA.fields)

# --- Devices (dimension; for device fingerprinting)
DEVICES_RAW_SCHEMA = StructType(
    [
        StructField("device_id", StringType(), False),
        StructField("customer_id", StringType(), True),
        StructField("device_type", StringType(), True),  # mobile, browser, etc.
        StructField("first_seen_ts", TimestampType(), True),
        StructField("ingestion_ts", TimestampType(), True),
    ]
)
DEVICES_CLEAN_SCHEMA = StructType(DEVICES_RAW_SCHEMA.fields)

# --- Merchants (dimension; for merchant risk score)
MERCHANTS_RAW_SCHEMA = StructType(
    [
        StructField("merchant_id", StringType(), False),
        StructField("merchant_name", StringType(), True),
        StructField("mcc", StringType(), True),
        StructField("country_code", StringType(), True),
        StructField("historical_fraud_rate", DoubleType(), True),  # 0.0–1.0
        StructField("ingestion_ts", TimestampType(), True),
    ]
)
MERCHANTS_CLEAN_SCHEMA = StructType(MERCHANTS_RAW_SCHEMA.fields)


def get_raw_schema(entity: str) -> StructType:
    """Return raw schema for entity: transactions, customers, cards, devices, merchants."""
    schemas = {
        "transactions": TRANSACTIONS_RAW_SCHEMA,
        "customers": CUSTOMERS_RAW_SCHEMA,
        "cards": CARDS_RAW_SCHEMA,
        "devices": DEVICES_RAW_SCHEMA,
        "merchants": MERCHANTS_RAW_SCHEMA,
    }
    if entity not in schemas:
        raise ValueError(f"Unknown entity: {entity}. Use one of {list(schemas)}")
    return schemas[entity]


def get_clean_schema(entity: str) -> StructType:
    """Return clean schema for entity (transactions includes is_fraud)."""
    if entity == "transactions":
        return TRANSACTIONS_CLEAN_SCHEMA
    return get_raw_schema(entity)
