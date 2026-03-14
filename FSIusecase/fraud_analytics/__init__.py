# Fraud Analytics package - Databricks-style fraud detection
# Catalog: snair, Schema: snairlearn

from fraud_analytics.config import (
    CATALOG,
    SCHEMA,
    get_table_name,
    get_raw_table_name,
)

__all__ = [
    "CATALOG",
    "SCHEMA",
    "get_table_name",
    "get_raw_table_name",
]
