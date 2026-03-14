# Databricks notebook source

# MAGIC %md
# MAGIC # From Operational Database to Business Intelligence
# MAGIC
# MAGIC **Lakebase** brings PostgreSQL natively into the Databricks Lakehouse.
# MAGIC
# MAGIC This notebook demonstrates how operational data in Lakebase flows seamlessly into analytics — no ETL pipelines, no CDC infrastructure, no separate tools.
# MAGIC
# MAGIC <img src="https://docs.databricks.com/en/_static/images/lakehouse-arch.png" width="600"/>

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 1: Connect to Lakebase (PostgreSQL)
# MAGIC
# MAGIC Lakebase provides a standard PostgreSQL wire protocol. Any tool that speaks Postgres — ORMs, JDBC, psycopg2 — connects directly.

# COMMAND ----------

# Connect to the Lakebase operational database
jdbc_url = (
    "jdbc:postgresql://ep-gentle-fog-d2inpl41.database.us-east-1.cloud.databricks.com:5432"
    "/sreebase_app?sslmode=require"
)

# Read live customer data from the operational database
customers_df = (spark.read
    .format("jdbc")
    .option("url", jdbc_url)
    .option("dbtable", "customers")
    .option("user", spark.conf.get("spark.databricks.userContext.userName", ""))
    .option("password", dbutils.secrets.get(scope="lakebase", key="token"))
    .load()
)

print(f"Connected to Lakebase — {customers_df.count()} customers in the operational database")
display(customers_df.select("id", "name", "email", "tier").orderBy("id").limit(10))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 2: Read Order Data

# COMMAND ----------

# Read orders from the operational database
orders_df = (spark.read
    .format("jdbc")
    .option("url", jdbc_url)
    .option("dbtable", "orders")
    .option("user", spark.conf.get("spark.databricks.userContext.userName", ""))
    .option("password", dbutils.secrets.get(scope="lakebase", key="token"))
    .load()
)

print(f"Loaded {orders_df.count()} orders from Lakebase")
display(orders_df.groupBy("status").count().orderBy("count", ascending=False))

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 3: Unified Analytics
# MAGIC
# MAGIC With the data in Spark, we can immediately run analytics — joining across tables, aggregating, and visualizing — all on the same platform.

# COMMAND ----------

from pyspark.sql import functions as F

# Join customers and orders for a revenue analysis
revenue_df = (customers_df.alias("c")
    .join(orders_df.alias("o"), F.col("c.id") == F.col("o.customer_id"))
    .groupBy("c.tier")
    .agg(
        F.countDistinct("c.id").alias("customers"),
        F.count("o.id").alias("orders"),
        F.sum("o.total").alias("total_revenue"),
        F.avg("o.total").alias("avg_order_value")
    )
    .orderBy(F.desc("total_revenue"))
)

display(revenue_df)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Step 4: Write to Unity Catalog
# MAGIC
# MAGIC The operational data is now available as governed Delta tables — queryable by SQL warehouses, dashboards, ML models, and AI applications.

# COMMAND ----------

# Persist to Unity Catalog as Delta tables
revenue_df.write.format("delta").mode("overwrite").saveAsTable("sree_lakebase_catalog.cio_demo_v2.revenue_by_tier")

print("Data written to Unity Catalog: sree_lakebase_catalog.cio_demo_v2.revenue_by_tier")
print("Now available for dashboards, ML models, and AI applications.")

# COMMAND ----------

# MAGIC %sql
# MAGIC -- Query the same data from SQL — it's now a first-class Delta table
# MAGIC SELECT * FROM sree_lakebase_catalog.cio_demo_v2.revenue_by_tier
# MAGIC ORDER BY total_revenue DESC

# COMMAND ----------

# MAGIC %md
# MAGIC ## The Result
# MAGIC
# MAGIC | What | How |
# MAGIC |------|-----|
# MAGIC | **Operational data** | Lives in Lakebase (PostgreSQL) — your apps read/write here |
# MAGIC | **Analytics** | Same data, queried via Spark and SQL warehouses |
# MAGIC | **Governance** | Unity Catalog — one permission model, one audit trail |
# MAGIC | **AI/ML** | Delta tables feed feature stores, model training, and GenAI |
# MAGIC
# MAGIC **One platform. One copy of truth. Zero ETL.**
