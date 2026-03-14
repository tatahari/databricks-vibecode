# Fraud Analytics Solution – Module & Notebook Structure

Databricks-style fraud analytics for a bank. Uses **catalog `snair`** and **schema `snairlearn`**.

---

## Recommended Layout

```
FSIusecase/
├── PROJECT_STRUCTURE.md          # This file – high-level layout and roles
├── README.md                     # How to run (local vs Databricks)
├── requirements.txt              # Python deps (pyspark, delta-spark, etc.)
│
├── fraud_analytics/              # Main Python package (reusable across notebooks/jobs)
│   ├── __init__.py
│   ├── config.py                 # Catalog, schema, table names, paths
│   ├── schemas.py                # StructType definitions for all entities
│   ├── ingestion.py              # Delta table creation, sample data generation
│   ├── feature_engineering.py    # Feature computation → features_delta
│   ├── model_training.py         # Train/eval, MLflow logging, baseline + tree model
│   ├── scoring.py                # Streaming/micro-batch scoring pipeline
│   └── monitoring.py             # Prediction logging, drift checks, retrain triggers
│
├── notebooks/                    # Optional: Databricks notebooks that call the package
│   ├── 01_ingestion_schemas.py   # Run ingestion + schema setup
│   ├── 02_feature_engineering.py
│   ├── 03_model_training.py
│   ├── 04_scoring_pipeline.py
│   └── 05_monitoring_retraining.py
│
└── jobs/                         # Optional: Job definitions (JSON or configs)
    └── job_config_example.json
```

---

## Roles of Each Component

| Component | Role |
|-----------|------|
| **config.py** | Single place for `snair.snairlearn`, table names, and paths. Easy to switch envs. |
| **schemas.py** | All Spark `StructType`/`StructField` for transactions, customers, cards, devices, merchants. |
| **ingestion.py** | Create raw/cleaned Delta tables; generate sample data for local runs. |
| **feature_engineering.py** | Build fraud features (counts, amounts, distance, merchant risk); write `features_delta`. |
| **model_training.py** | Train/validation split, LogisticRegression + tree (XGBoost/LightGBM on Spark), ROC-AUC, PR, confusion matrix, MLflow logging. |
| **scoring.py** | Read transactions (Delta/Kafka-like), join features, score model, output fraud_score + decision (approve/review/decline). |
| **monitoring.py** | Log to `fraud_predictions_log`, drift checks, retraining trigger logic. |
| **notebooks/*.py** | Thin wrappers that get `SparkSession`, set parameters, and call the package. Can be converted to .ipynb for Databricks. |

---

## Table Naming (catalog `snair`, schema `snairlearn`)

- **Raw:** `snair.snairlearn.raw_transactions`, `raw_customers`, `raw_cards`, `raw_devices`, `raw_merchants`
- **Cleaned:** `snair.snairlearn.transactions`, `customers`, `cards`, `devices`, `merchants`
- **Features:** `snair.snairlearn.features_delta`
- **Predictions log:** `snair.snairlearn.fraud_predictions_log`
- **Model scoring output:** `snair.snairlearn.scored_transactions` (or stream sink)

---

## Execution Order

1. **01_ingestion_schemas** – Create catalog/schema if needed, create raw + cleaned Delta tables, generate sample data.
2. **02_feature_engineering** – Run feature jobs; populate `features_delta` with `is_fraud` label.
3. **03_model_training** – Train and evaluate models; log to MLflow; register best model.
4. **04_scoring_pipeline** – Run streaming or micro-batch scoring; write fraud_score and decision.
5. **05_monitoring_retraining** – Log predictions, run drift checks, trigger retraining when needed.

Next: implementation starts with **ingestion + schemas** (config, schemas, Delta tables, sample data).
