# Databricks notebook source
# MAGIC %md
# MAGIC # 01 – Data model & ingestion
# MAGIC Creates Delta tables (raw + cleaned) in **catalog snair, schema snairlearn** and optionally loads sample data.

# COMMAND ----------

# Install package in Databricks if needed (e.g. from repo or wheel)
# %pip install -e /Workspace/Repos/.../FSIusecase

# COMMAND ----------

from pyspark.sql import SparkSession

# In Databricks: spark is already available
# For local runs: spark = SparkSession.builder.appName("fraud_ingestion").getOrCreate()
spark = SparkSession.builder.getOrCreate()

# COMMAND ----------

# Optional: use path-based Delta for local runs (set in config or here)
import fraud_analytics.config as cfg
# cfg.DELTA_BASE_PATH = "/tmp/fraud_delta"  # Uncomment for local path-based tables

# COMMAND ----------

from fraud_analytics.ingestion import (
    ensure_catalog_and_schema,
    create_raw_delta_tables,
    create_cleaned_delta_tables,
    write_sample_data_to_delta,
)

# Create catalog/schema (no-op if already exist or UC not available)
ensure_catalog_and_schema(spark)

# Create raw and cleaned Delta tables
# Use use_path=True when running locally with DELTA_BASE_PATH set
use_path = bool(cfg.DELTA_BASE_PATH)
create_raw_delta_tables(spark, use_path=use_path)
create_cleaned_delta_tables(spark, use_path=use_path)

# COMMAND ----------

# Generate and write sample data (for local or small-dataset runs)
write_sample_data_to_delta(
    spark,
    output_layer="both",
    n_customers=100,
    n_transactions=5000,
    use_path=use_path,
)

# COMMAND ----------

# Quick verification: read cleaned transactions
from fraud_analytics.config import get_delta_path
if use_path:
    txn_path = get_delta_path("transactions", "clean")
    df = spark.read.format("delta").load(txn_path)
else:
    df = spark.table(cfg.get_clean_table_name("transactions"))
df.show(5)
print("Total rows:", df.count())

# COMMAND ----------

# Optional: show sample from each cleaned table
for entity in ["customers", "cards", "devices", "merchants"]:
    if use_path:
        path = get_delta_path(entity, "clean")
        tbl = spark.read.format("delta").load(path)
    else:
        tbl = spark.table(cfg.get_clean_table_name(entity))
    print(f"--- {entity}: {tbl.count()} rows ---")
    tbl.show(2)
