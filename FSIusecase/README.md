# Fraud Analytics Solution (Databricks-style)

Bank fraud analytics using **catalog `snair`** and **schema `snairlearn`**. Implemented in Python + PySpark with Delta.

## Structure

- **fraud_analytics/** – Core package: config, schemas, ingestion, feature engineering, training, scoring, monitoring.
- **notebooks/** – Entrypoints (e.g. `01_ingestion_schemas.py`) that call the package; can be run as Databricks notebooks or scripts.
- **PROJECT_STRUCTURE.md** – Detailed module and table layout.

## Running locally (small dataset)

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Set path-based Delta so tables are created under a local directory (no Unity Catalog):
   - In `fraud_analytics/config.py` set e.g. `DELTA_BASE_PATH = "/tmp/fraud_delta"`.
   - Or in the notebook/script: `import fraud_analytics.config as cfg; cfg.DELTA_BASE_PATH = "/tmp/fraud_delta"`.

3. Run ingestion (creates raw + cleaned Delta tables and sample data):
   ```bash
   cd /path/to/FSIusecase
   python -c "
   from pyspark.sql import SparkSession
   import fraud_analytics.config as cfg
   cfg.DELTA_BASE_PATH = '/tmp/fraud_delta'
   spark = SparkSession.builder.appName('fraud_ingestion').config('spark.sql.extensions', 'io.delta.sql.DeltaSparkSessionExtension').config('spark.sql.catalog.spark_catalog', 'org.apache.spark.sql.delta.catalog.DeltaCatalog').getOrCreate()
   from fraud_analytics.ingestion import ensure_catalog_and_schema, create_raw_delta_tables, create_cleaned_delta_tables, write_sample_data_to_delta
   ensure_catalog_and_schema(spark)
   create_raw_delta_tables(spark, use_path=True)
   create_cleaned_delta_tables(spark, use_path=True)
   write_sample_data_to_delta(spark, output_layer='both', n_customers=100, n_transactions=5000, use_path=True)
   print('Done.')
   "
   ```

   Or run the notebook as a script (after setting `DELTA_BASE_PATH`):
   ```bash
   python notebooks/01_ingestion_schemas.py
   ```

## On Databricks

- Attach the repo or copy the project to the workspace.
- Run notebooks in order: `01_ingestion_schemas` → `02_feature_engineering` → …  
- Leave `DELTA_BASE_PATH = None` to use Unity Catalog tables `snair.snairlearn.*`.

## Tables (snair.snairlearn)

| Layer  | Tables |
|--------|--------|
| Raw    | raw_transactions, raw_customers, raw_cards, raw_devices, raw_merchants |
| Clean  | transactions, customers, cards, devices, merchants |
| ML     | features_delta, fraud_predictions_log, scored_transactions |

Next steps: feature engineering (notebook 02), then model training, scoring, and monitoring.
