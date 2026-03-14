# Databricks notebook source
# MAGIC %md
# MAGIC # BMS Modernization Demo - Configuration
# MAGIC
# MAGIC **Purpose:** Central configuration for the BookMyShow (BMS) Medallion Architecture demo.
# MAGIC
# MAGIC This notebook defines catalog, schema names, and shared parameters used across all demo notebooks.
# MAGIC
# MAGIC **Run this notebook first** before executing any other notebook in the series.

# COMMAND ----------

# MAGIC %md
# MAGIC ## Configuration Parameters

# COMMAND ----------

# -- Catalog and Schema Configuration --
# Change these to match your environment
CATALOG = "bms_demo"
BRONZE_SCHEMA = "bronze"
SILVER_SCHEMA = "silver"
GOLD_SCHEMA = "gold"
ANALYTICS_SCHEMA = "silver_analytics"  # For Pattern B: masking workaround

# Full schema paths
BRONZE = f"{CATALOG}.{BRONZE_SCHEMA}"
SILVER = f"{CATALOG}.{SILVER_SCHEMA}"
GOLD = f"{CATALOG}.{GOLD_SCHEMA}"
ANALYTICS = f"{CATALOG}.{ANALYTICS_SCHEMA}"

# -- Data Generation Parameters --
NUM_USERS = 50_000
NUM_WEB_EVENTS = 2_000_000
NUM_TRANSACTIONS = 500_000
DATA_START_DATE = "2022-01-01"
DATA_END_DATE = "2024-12-31"

# -- Session Configuration --
SESSION_TIMEOUT_MINUTES = 30  # Inactivity timeout for sessionization

print(f"Catalog:        {CATALOG}")
print(f"Bronze Schema:  {BRONZE}")
print(f"Silver Schema:  {SILVER}")
print(f"Gold Schema:    {GOLD}")
print(f"Analytics:      {ANALYTICS}")
print(f"Data Range:     {DATA_START_DATE} to {DATA_END_DATE}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Create Catalog and Schemas

# COMMAND ----------

spark.sql(f"CREATE CATALOG IF NOT EXISTS {CATALOG}")
spark.sql(f"USE CATALOG {CATALOG}")

for schema in [BRONZE_SCHEMA, SILVER_SCHEMA, GOLD_SCHEMA, ANALYTICS_SCHEMA]:
    spark.sql(f"""
        CREATE SCHEMA IF NOT EXISTS {schema}
        COMMENT 'BMS Modernization Demo - {schema} layer'
    """)

print("All schemas created successfully.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Verify Setup

# COMMAND ----------

display(spark.sql(f"SHOW SCHEMAS IN {CATALOG}"))
