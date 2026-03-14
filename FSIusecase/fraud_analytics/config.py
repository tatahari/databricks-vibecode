"""
Central configuration for the fraud analytics solution.
Uses catalog `snair` and schema `snairlearn`.
Idiomatic for Databricks: switch env by changing CATALOG/SCHEMA or using widget params.
"""

# --- Catalog & schema (Databricks Unity Catalog)
CATALOG = "snair"
SCHEMA = "snairlearn"

# --- Base path for Delta tables (when using DBFS/cloud storage paths instead of UC)
# On Databricks you may use f"/Volumes/{CATALOG}/{SCHEMA}/..." or external locations
DELTA_BASE_PATH = None  # Set e.g. "/tmp/fraud_delta" for local runs; None = use UC only

# --- Raw table names (landing zone)
RAW_TABLES = {
    "transactions": "raw_transactions",
    "customers": "raw_customers",
    "cards": "raw_cards",
    "devices": "raw_devices",
    "merchants": "raw_merchants",
}

# --- Cleaned / curated table names
CLEAN_TABLES = {
    "transactions": "transactions",
    "customers": "customers",
    "cards": "cards",
    "devices": "devices",
    "merchants": "merchants",
}

# --- Feature and ML tables
FEATURES_TABLE = "features_delta"
PREDICTIONS_LOG_TABLE = "fraud_predictions_log"
SCORED_TRANSACTIONS_TABLE = "scored_transactions"


def get_table_name(name: str, layer: str = "clean") -> str:
    """Return full table name: catalog.schema.table_name."""
    mapping = CLEAN_TABLES if layer == "clean" else RAW_TABLES
    table = mapping.get(name, name)
    return f"{CATALOG}.{SCHEMA}.{table}"


def get_raw_table_name(name: str) -> str:
    """Convenience: full name for a raw table."""
    return get_table_name(name, layer="raw")


def get_clean_table_name(name: str) -> str:
    """Convenience: full name for a cleaned table."""
    return get_table_name(name, layer="clean")


def get_delta_path(table_key: str, layer: str = "clean") -> str | None:
    """If using path-based Delta (e.g. local), return base path for a table."""
    if not DELTA_BASE_PATH:
        return None
    mapping = CLEAN_TABLES if layer == "clean" else RAW_TABLES
    table = mapping.get(table_key, table_key)
    return f"{DELTA_BASE_PATH}/{layer}/{table}"
