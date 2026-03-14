# Purpose of This Codebase

## Overview

This repository implements a **Databricks-based fraud analytics solution for a bank**. The code is designed to detect and score potentially fraudulent transactions in near real time, train and evaluate fraud-detection models, and support ongoing monitoring and retraining. It is written in **Python and PySpark** in a style intended for **Databricks** (including Delta Lake and Unity Catalog), and is structured so it can be run on Databricks or locally against a small dataset.

---

## Business and Problem Context

- **Domain:** Banking / financial services.  
- **Problem:** Identify fraudulent transactions while minimizing false positives (unnecessary blocks or reviews) and false negatives (missed fraud).  
- **Goal:** Provide a single, modular pipeline that covers data ingestion, feature engineering, model training, live (or micro-batch) scoring, and monitoring/retraining, so that the bank can deploy and maintain a fraud detection system in one place.

---

## What This Solution Does

1. **Data model and ingestion**  
   Defines and creates the data foundation: schemas and Delta tables for **transactions**, **customers**, **cards**, **devices**, and **merchants** in a **raw** and a **cleaned** layer. It includes sample data generation so the pipeline can be run and tested locally or in a dev environment without production data.

2. **Feature engineering**  
   Builds fraud-relevant features (e.g. transaction counts and amounts over 5/15/60 minutes per customer, card, device, or IP; distance from the customer’s home branch; merchant risk score) and writes them to a unified **features_delta** table with a label column **is_fraud** for model training.

3. **Model training and evaluation**  
   Trains and evaluates models (e.g. a baseline logistic regression and a tree-based model such as XGBoost or LightGBM on Spark) with train/validation split, ROC-AUC, precision–recall, and confusion matrix. It is structured to log metrics and models (e.g. via MLflow) for tracking and model selection.

4. **Scoring pipeline**  
   Runs a streaming or micro-batch job that reads incoming transactions (from a Delta or Kafka-like source), joins them to the latest features, applies the chosen fraud model, and outputs a **fraud_score** and a **decision** (e.g. approve / review / decline). The design allows this to be wrapped in a Databricks Job for production.

5. **Monitoring and retraining hooks**  
   Logs predictions, scores, and outcomes to a **fraud_predictions_log** Delta table; adds logic for data drift checks (e.g. distribution changes in scores or features) and for triggering a retraining workflow when drift or performance degradation is detected.

---

## Key Technical Choices

- **Platform:** Databricks (notebooks/jobs, Delta Lake, optional Unity Catalog).  
- **Language and API:** Python and PySpark (Databricks-style Spark usage).  
- **Storage:** Delta tables for raw, cleaned, feature, and prediction tables.  
- **Catalog and schema:** All tables live under **catalog `snair`** and **schema `snairlearn`** so that object names and permissions are consistent and discoverable.  
- **Code organization:** A reusable **fraud_analytics** Python package (config, schemas, ingestion, feature engineering, training, scoring, monitoring) plus thin **notebooks** that call into the package, so the same logic can be run in Databricks or from a connected IDE/CLI.

---

## Intended Users and Environments

- **Data and ML engineers** who develop, run, or maintain the fraud pipeline on Databricks or in a Spark-capable environment.  
- **Local / dev use:** Running with path-based Delta and generated sample data to validate the pipeline without production data.  
- **Production use:** Running on Databricks with Unity Catalog tables in `snair.snairlearn`, with scoring and monitoring jobs scheduled or triggered by events.

---

## How the Code Is Organized

- **fraud_analytics/** – Core package: configuration (catalog, schema, table names), schemas, ingestion, feature engineering, model training, scoring, and monitoring.  
- **notebooks/** – Step-by-step entrypoints (e.g. 01 ingestion and schemas, 02 feature engineering, 03 training, 04 scoring, 05 monitoring/retraining) that obtain a Spark session and call the package.  
- **Config:** A single place (`config.py`) to set catalog `snair`, schema `snairlearn`, and optional base path for local Delta storage.  
- **Execution order:** Ingestion → feature engineering → model training → scoring pipeline → monitoring and retraining, so that the purpose of each step is clear and the pipeline can be run or scheduled in sequence.

---

## Summary

This codebase exists to provide a **complete, modular, bank fraud analytics pipeline** on Databricks: from raw and cleaned data and schemas, through feature engineering and model training, to scoring and monitoring, with a clear place for retraining when drift or performance degrades. The purpose is to give the bank a single, maintainable codebase that can be run locally for development and on Databricks for production, using catalog **snair** and schema **snairlearn** throughout.
