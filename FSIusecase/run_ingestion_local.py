#!/usr/bin/env python3
"""
Run ingestion locally with path-based Delta (no Unity Catalog).
Creates raw + cleaned tables under DELTA_BASE_PATH and loads sample data.
Usage: python run_ingestion_local.py
"""
import os
import sys

# Use path-based Delta for local runs
os.environ.setdefault("FRAUD_DELTA_PATH", "/tmp/fraud_delta")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fraud_analytics.config as cfg
cfg.DELTA_BASE_PATH = os.environ.get("FRAUD_DELTA_PATH", "/tmp/fraud_delta")

from pyspark.sql import SparkSession
from fraud_analytics.ingestion import (
    ensure_catalog_and_schema,
    create_raw_delta_tables,
    create_cleaned_delta_tables,
    write_sample_data_to_delta,
)

def main():
    spark = (
        SparkSession.builder.appName("fraud_ingestion_local")
        .config("spark.sql.extensions", "io.delta.sql.DeltaSparkSessionExtension")
        .config("spark.sql.catalog.spark_catalog", "org.apache.spark.sql.delta.catalog.DeltaCatalog")
        .getOrCreate()
    )
    ensure_catalog_and_schema(spark)
    create_raw_delta_tables(spark, use_path=True)
    create_cleaned_delta_tables(spark, use_path=True)
    write_sample_data_to_delta(
        spark,
        output_layer="both",
        n_customers=100,
        n_transactions=5000,
        use_path=True,
    )
    print("Ingestion done. Delta tables under:", cfg.DELTA_BASE_PATH)

if __name__ == "__main__":
    main()
