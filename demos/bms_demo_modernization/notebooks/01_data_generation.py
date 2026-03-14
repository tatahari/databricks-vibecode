# Databricks notebook source
# MAGIC %md
# MAGIC # 01 - Synthetic Data Generation
# MAGIC
# MAGIC **Purpose:** Generate realistic synthetic datasets that mimic BookMyShow's data patterns.
# MAGIC
# MAGIC This creates three core datasets:
# MAGIC 1. **Users** - User master data (MariaDB/MongoDB source simulation)
# MAGIC 2. **Web Events** - Behavioral/analytics events (Google Analytics via BigQuery → S3 → Databricks)
# MAGIC 3. **Transactions** - Booking transactions (MySQL source simulation)
# MAGIC
# MAGIC **Key Design Decisions:**
# MAGIC - Data spans 2022-2024 to simulate the "data retained since inception" challenge
# MAGIC - ~2M web events to demonstrate performance issues with large behavior tables
# MAGIC - Realistic event names, channels, devices matching entertainment ticketing patterns
# MAGIC - PII columns included (email, phone, IP) to demonstrate masking scenarios

# COMMAND ----------

# MAGIC %run ./00_config

# COMMAND ----------

# MAGIC %md
# MAGIC ## Install Dependencies

# COMMAND ----------

# MAGIC %pip install faker mimesis
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

# Re-import config after Python restart
# MAGIC %run ./00_config

# COMMAND ----------

import pyspark.sql.functions as F
import pyspark.sql.types as T
from pyspark.sql import Row
from datetime import datetime, timedelta
import random
import hashlib
import uuid

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Generate User Master Data
# MAGIC
# MAGIC Simulates user registrations from MariaDB/MongoDB sources.
# MAGIC Includes PII fields (email, phone, full_name) that will be masked in Bronze.

# COMMAND ----------

def generate_users(num_users):
    """Generate realistic user data mimicking BMS user profiles."""

    cities = [
        "Mumbai", "Delhi", "Bangalore", "Hyderabad", "Chennai",
        "Kolkata", "Pune", "Ahmedabad", "Jaipur", "Lucknow",
        "Chandigarh", "Kochi", "Goa", "Indore", "Nagpur",
        "Coimbatore", "Visakhapatnam", "Bhopal", "Patna", "Surat"
    ]
    countries = ["India"]
    tiers = ["free", "free", "free", "silver", "silver", "gold", "platinum"]
    languages = ["en", "hi", "ta", "te", "mr", "bn", "kn", "ml"]
    devices = ["mobile", "desktop", "tablet"]
    statuses = ["active", "active", "active", "active", "inactive", "suspended"]

    rows = []
    base_date = datetime(2012, 1, 1)
    end_date = datetime(2024, 12, 31)
    delta_days = (end_date - base_date).days

    for i in range(num_users):
        user_id = f"USR_{i+1:07d}"
        reg_date = base_date + timedelta(days=random.randint(0, delta_days))
        city = random.choice(cities)

        rows.append(Row(
            user_id=user_id,
            email=f"user_{i+1}@{'gmail.com' if random.random() > 0.3 else 'yahoo.com'}",
            phone=f"+91{random.randint(7000000000, 9999999999)}",
            full_name=f"User {i+1}",
            registration_date=reg_date.strftime("%Y-%m-%d"),
            account_status=random.choice(statuses),
            subscription_tier=random.choice(tiers),
            preferred_language=random.choice(languages),
            city=city,
            country=random.choice(countries),
            device_type=random.choice(devices),
            created_at=reg_date.strftime("%Y-%m-%d %H:%M:%S"),
            updated_at=(reg_date + timedelta(days=random.randint(0, 365))).strftime("%Y-%m-%d %H:%M:%S"),
            source_system="mariadb" if random.random() > 0.3 else "mongodb"
        ))

    return rows

# Generate user data
user_rows = generate_users(NUM_USERS)
users_df = spark.createDataFrame(user_rows)

print(f"Generated {users_df.count()} users")
display(users_df.limit(5))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. Generate Web Events (Behavioral/Analytics Data)
# MAGIC
# MAGIC Simulates Google Analytics behavioral data that flows through:
# MAGIC `GA → BigQuery → S3 → Databricks`
# MAGIC
# MAGIC This is the **largest dataset** and the primary source of performance challenges.
# MAGIC Event types mirror a real entertainment ticketing platform.

# COMMAND ----------

def generate_web_events_batch(user_ids, batch_size, start_date, end_date):
    """Generate realistic web event data mimicking BMS behavioral patterns."""

    event_names = [
        "page_view", "page_view", "page_view",  # Most common
        "search", "search",
        "event_detail_view", "event_detail_view",
        "seat_selection", "seat_selection",
        "add_to_cart",
        "begin_checkout",
        "purchase_complete",
        "login", "signup",
        "filter_applied", "sort_applied",
        "share_event", "add_to_wishlist",
        "review_submit", "notification_click",
        "app_install", "app_open",
        "banner_click", "offer_viewed"
    ]

    pages = [
        "/", "/movies", "/events", "/sports", "/plays",
        "/movies/detail/{}", "/events/detail/{}",
        "/search?q={}", "/checkout", "/payment",
        "/profile", "/bookings", "/offers",
        "/city/{}", "/venue/{}"
    ]

    channels = [
        "organic_search", "organic_search", "organic_search",
        "direct", "direct",
        "paid_search", "paid_search",
        "social_media",
        "email_campaign",
        "push_notification",
        "referral",
        "display_ads"
    ]

    devices = ["mobile", "mobile", "mobile", "desktop", "desktop", "tablet"]
    platforms = ["android", "ios", "web", "web", "web"]

    cities = [
        "Mumbai", "Delhi", "Bangalore", "Hyderabad", "Chennai",
        "Kolkata", "Pune", "Ahmedabad", "Jaipur", "Lucknow"
    ]

    referrers = [
        "https://www.google.com", "https://www.google.co.in",
        "https://www.facebook.com", "https://www.instagram.com",
        "https://t.co", "", "", ""  # Direct traffic = empty referrer
    ]

    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date, "%Y-%m-%d")
    delta_days = (end_dt - start_dt).days

    rows = []
    for _ in range(batch_size):
        user_id = random.choice(user_ids)
        event_date = start_dt + timedelta(days=random.randint(0, delta_days))
        event_hour = random.choices(range(24), weights=[
            1, 1, 1, 1, 1, 2, 3, 5, 7, 8, 9, 10,  # 0-11 AM
            9, 8, 7, 6, 7, 8, 10, 12, 11, 8, 5, 3   # 12-11 PM
        ])[0]
        event_ts = event_date.replace(
            hour=event_hour,
            minute=random.randint(0, 59),
            second=random.randint(0, 59)
        )

        session_id = hashlib.md5(
            f"{user_id}_{event_date.strftime('%Y%m%d')}_{event_hour // 4}_{random.randint(1, 3)}".encode()
        ).hexdigest()[:16]

        device = random.choice(devices)
        city = random.choice(cities)

        rows.append(Row(
            event_id=str(uuid.uuid4()),
            event_ts=event_ts.strftime("%Y-%m-%d %H:%M:%S"),
            user_id=user_id,
            session_id=f"SES_{session_id}",
            event_name=random.choice(event_names),
            page_url=random.choice(pages),
            referrer_url=random.choice(referrers),
            device_type=device,
            channel=random.choice(channels),
            geo_country="India",
            geo_city=city,
            platform=random.choice(platforms),
            ip_address=f"{random.randint(1,255)}.{random.randint(0,255)}.{random.randint(0,255)}.{random.randint(0,255)}",
            user_agent=f"Mozilla/5.0 ({'Mobile' if device == 'mobile' else 'Desktop'})",
            screen_resolution=f"{random.choice(['1080x1920', '1440x2560', '768x1024', '1920x1080'])}",
            ga_client_id=f"GA1.2.{random.randint(100000000, 999999999)}.{random.randint(1600000000, 1700000000)}"
        ))

    return rows

# Generate in batches for memory efficiency
user_ids = [f"USR_{i+1:07d}" for i in range(NUM_USERS)]
batch_size = 200_000
all_events = []

for batch_num in range(NUM_WEB_EVENTS // batch_size):
    batch = generate_web_events_batch(user_ids, batch_size, DATA_START_DATE, DATA_END_DATE)
    all_events.extend(batch)
    print(f"  Batch {batch_num + 1}/{NUM_WEB_EVENTS // batch_size} generated ({len(all_events):,} events)")

events_df = spark.createDataFrame(all_events)
print(f"\nTotal web events generated: {events_df.count():,}")
display(events_df.limit(5))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Generate Transaction Data
# MAGIC
# MAGIC Simulates booking transactions from MySQL source.
# MAGIC Includes ticket purchases for movies, events, sports, and plays.

# COMMAND ----------

def generate_transactions(user_ids, num_txns, start_date, end_date):
    """Generate realistic booking transaction data."""

    event_categories = ["movie", "movie", "movie", "event", "sports", "play", "comedy_show"]
    payment_methods = ["credit_card", "debit_card", "upi", "upi", "upi", "wallet", "net_banking"]
    currencies = ["INR"]
    statuses = ["completed", "completed", "completed", "completed", "refunded", "cancelled"]

    venues = {
        "Mumbai": ["PVR Phoenix", "INOX Nariman Point", "Carnival Cinemas Andheri", "NCPA"],
        "Delhi": ["PVR Select City", "INOX Nehru Place", "Siri Fort Auditorium"],
        "Bangalore": ["PVR Orion", "INOX Garuda", "Rangashankara"],
        "Hyderabad": ["PVR Next Galleria", "INOX GVK One", "Shilpakala Vedika"],
        "Chennai": ["PVR VR Mall", "INOX The Marina", "Music Academy"]
    }

    cities = list(venues.keys())
    start_dt = datetime.strptime(start_date, "%Y-%m-%d")
    end_dt = datetime.strptime(end_date, "%Y-%m-%d")
    delta_days = (end_dt - start_dt).days

    rows = []
    for i in range(num_txns):
        city = random.choice(cities)
        category = random.choice(event_categories)
        txn_date = start_dt + timedelta(days=random.randint(0, delta_days))

        # Price varies by category
        base_prices = {"movie": 250, "event": 1500, "sports": 800, "play": 600, "comedy_show": 999}
        base = base_prices.get(category, 500)
        num_tickets = random.choices([1, 2, 3, 4], weights=[20, 40, 25, 15])[0]
        amount = round(base * num_tickets * random.uniform(0.8, 2.5), 2)

        rows.append(Row(
            txn_id=f"TXN_{i+1:08d}",
            user_id=random.choice(user_ids),
            email=f"user_{random.randint(1, NUM_USERS)}@gmail.com",
            txn_date=txn_date.strftime("%Y-%m-%d"),
            txn_timestamp=txn_date.replace(
                hour=random.randint(8, 23),
                minute=random.randint(0, 59)
            ).strftime("%Y-%m-%d %H:%M:%S"),
            txn_amount=amount,
            currency=random.choice(currencies),
            payment_method=random.choice(payment_methods),
            num_tickets=num_tickets,
            event_category=category,
            event_name=f"{category.title()} Event {random.randint(1, 500)}",
            venue_name=random.choice(venues[city]),
            venue_id=f"VEN_{random.randint(1, 200):04d}",
            city=city,
            txn_status=random.choice(statuses),
            coupon_code=f"SAVE{random.randint(10, 50)}" if random.random() < 0.2 else None,
            source_system="mysql"
        ))

    return rows

txn_rows = generate_transactions(user_ids, NUM_TRANSACTIONS, DATA_START_DATE, DATA_END_DATE)
txns_df = spark.createDataFrame(txn_rows)

print(f"Generated {txns_df.count():,} transactions")
display(txns_df.limit(5))

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Write Raw Data to Bronze (Temporary Staging)
# MAGIC
# MAGIC Save the generated data as Delta tables in Bronze.
# MAGIC This simulates the raw data landing from source systems.

# COMMAND ----------

# Write Users
(users_df
 .withColumn("ingest_timestamp", F.current_timestamp())
 .write
 .mode("overwrite")
 .saveAsTable(f"{BRONZE}.user_raw")
)
print(f"Wrote users to {BRONZE}.user_raw")

# Write Web Events
(events_df
 .withColumn("event_ts", F.to_timestamp("event_ts"))
 .withColumn("event_date", F.to_date("event_ts"))
 .withColumn("ingest_timestamp", F.current_timestamp())
 .withColumn("source_system", F.lit("bigquery_ga"))
 .write
 .mode("overwrite")
 .saveAsTable(f"{BRONZE}.web_events_raw")
)
print(f"Wrote web events to {BRONZE}.web_events_raw")

# Write Transactions
(txns_df
 .withColumn("txn_timestamp", F.to_timestamp("txn_timestamp"))
 .withColumn("txn_date", F.to_date("txn_date"))
 .withColumn("ingest_timestamp", F.current_timestamp())
 .write
 .mode("overwrite")
 .saveAsTable(f"{BRONZE}.txn_raw")
)
print(f"Wrote transactions to {BRONZE}.txn_raw")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Data Summary

# COMMAND ----------

print("=" * 60)
print("BMS Demo - Synthetic Data Summary")
print("=" * 60)
for table_name in ["user_raw", "web_events_raw", "txn_raw"]:
    count = spark.table(f"{BRONZE}.{table_name}").count()
    print(f"  {BRONZE}.{table_name}: {count:>12,} rows")
print("=" * 60)

# COMMAND ----------

# MAGIC %md
# MAGIC ## Data Profiles

# COMMAND ----------

# MAGIC %md
# MAGIC ### Web Events Distribution by Event Name

# COMMAND ----------

display(
    spark.table(f"{BRONZE}.web_events_raw")
    .groupBy("event_name")
    .agg(
        F.count("*").alias("event_count"),
        F.countDistinct("user_id").alias("unique_users")
    )
    .orderBy(F.desc("event_count"))
)

# COMMAND ----------

# MAGIC %md
# MAGIC ### Transactions by Category and City

# COMMAND ----------

display(
    spark.table(f"{BRONZE}.txn_raw")
    .groupBy("event_category", "city")
    .agg(
        F.count("*").alias("txn_count"),
        F.sum("txn_amount").alias("total_revenue"),
        F.avg("txn_amount").alias("avg_ticket_value")
    )
    .orderBy(F.desc("total_revenue"))
)
