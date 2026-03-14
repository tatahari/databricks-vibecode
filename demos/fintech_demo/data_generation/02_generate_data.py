# Databricks notebook source
# MAGIC %md
# MAGIC # Savera Demo - Synthetic Data Generation
# MAGIC Generates all synthetic data for the Savera wealth-tech demo.

# COMMAND ----------

# MAGIC %pip install faker polars
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

import random
import numpy as np
import polars as pl
from datetime import datetime, date, timedelta
from faker import Faker
import string
import math
from pyspark.sql import functions as F
from pyspark.sql.types import *

fake = Faker('en_IN')
np.random.seed(42)
random.seed(42)

CATALOG = "sree_lakebase_catalog"
BRONZE = f"{CATALOG}.savera_bronze"
GOLD = f"{CATALOG}.savera_gold"
ML = f"{CATALOG}.savera_ml"

def write_table(df, table_name):
    """Write a Polars DataFrame to Delta table, handling schema properly."""
    pdf = df.to_pandas()
    # Convert date/datetime string columns
    for col in pdf.columns:
        if pdf[col].dtype == object:
            # Try to detect date columns
            sample = pdf[col].dropna().head(5)
            if len(sample) > 0:
                s = str(sample.iloc[0])
                if len(s) == 10 and s[4] == '-' and s[7] == '-':
                    try:
                        pdf[col] = pd.to_datetime(pdf[col]).dt.date
                    except:
                        pass
                elif len(s) >= 19 and s[4] == '-' and s[7] == '-' and (s[10] == ' ' or s[10] == 'T'):
                    try:
                        pdf[col] = pd.to_datetime(pdf[col])
                    except:
                        pass
    sdf = spark.createDataFrame(pdf)
    sdf.write.mode("overwrite").option("overwriteSchema", "true").saveAsTable(table_name)
    count = spark.table(table_name).count()
    print(f"  Written {table_name}: {count:,} rows")
    return count

import pandas as pd

print("Libraries loaded, seed set.")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 1. Reference Data: Instruments

# COMMAND ----------

amcs = ["SBI", "HDFC", "ICICI_Prudential", "Axis", "Kotak", "Nippon", "Aditya_Birla", "DSP", "UTI", "Tata", "Mirae_Asset", "PGIM", "Canara_Robeco", "Bandhan", "Motilal_Oswal"]

mf_categories = {
    "Large_Cap": {"count": 30, "benchmark": "NIFTY50", "riskometer": "Moderately_High", "expense_range": (0.3, 1.2), "sub": ["Growth", "Value", "Blend"]},
    "Mid_Cap": {"count": 25, "benchmark": "NIFTYMIDCAP150", "riskometer": "High", "expense_range": (0.5, 1.8), "sub": ["Growth", "Value", "Blend"]},
    "Small_Cap": {"count": 25, "benchmark": "NIFTYSMALLCAP250", "riskometer": "Very_High", "expense_range": (0.6, 2.25), "sub": ["Growth", "Value"]},
    "Multi_Cap": {"count": 20, "benchmark": "NIFTY500", "riskometer": "High", "expense_range": (0.4, 1.5), "sub": ["Growth", "Blend"]},
    "ELSS": {"count": 15, "benchmark": "NIFTY500", "riskometer": "High", "expense_range": (0.5, 1.8), "sub": ["Growth"]},
    "Flexi_Cap": {"count": 20, "benchmark": "NIFTY500", "riskometer": "High", "expense_range": (0.4, 1.5), "sub": ["Growth", "Blend"]},
    "Debt_Short_Term": {"count": 20, "benchmark": "CRISIL_SHORT_TERM", "riskometer": "Low_to_Moderate", "expense_range": (0.2, 0.8), "sub": ["Corporate", "Banking_PSU"]},
    "Debt_Long_Term": {"count": 15, "benchmark": "CRISIL_COMPOSITE", "riskometer": "Moderate", "expense_range": (0.3, 1.0), "sub": ["Gilt", "Dynamic"]},
    "Liquid": {"count": 15, "benchmark": "CRISIL_LIQUID", "riskometer": "Low", "expense_range": (0.05, 0.3), "sub": ["Regular"]},
    "Hybrid": {"count": 15, "benchmark": "NIFTY50_HYBRID", "riskometer": "Moderate", "expense_range": (0.4, 1.5), "sub": ["Aggressive", "Conservative", "Balanced"]},
}

instruments = []
pid = 1
for cat, info in mf_categories.items():
    for i in range(info["count"]):
        amc = random.choice(amcs)
        sub = random.choice(info["sub"])
        instruments.append({
            "product_id": f"INS-{pid:06d}",
            "scheme_name": f"{amc} {cat.replace('_',' ')} Fund - {sub}",
            "product_type": "Mutual_Fund",
            "category": cat,
            "sub_category": sub,
            "benchmark_index": info["benchmark"],
            "amc_name": amc,
            "expense_ratio": round(random.uniform(*info["expense_range"]), 2),
            "riskometer": info["riskometer"],
            "launch_date": str(date(random.randint(2005, 2023), random.randint(1,12), random.randint(1,28))),
            "aum_crore": round(random.lognormvariate(7.5, 1.5), 0),
        })
        pid += 1

# Add equity instruments
equity_names = ["Reliance_Industries", "TCS", "HDFC_Bank", "Infosys", "ICICI_Bank", "Bharti_Airtel", "ITC", "Kotak_Mahindra", "LT", "Axis_Bank",
                "SBI", "HUL", "Bajaj_Finance", "Maruti_Suzuki", "Sun_Pharma", "Titan", "Asian_Paints", "Nestle", "Wipro", "Tech_Mahindra",
                "Power_Grid", "NTPC", "Coal_India", "ONGC", "Adani_Ports", "Ultratech_Cement", "Grasim", "Tata_Motors", "JSW_Steel", "Hindalco",
                "Divi_Labs", "Dr_Reddys", "Cipla", "Apollo_Hospitals", "Trent", "IndusInd_Bank", "Bajaj_Auto", "Eicher_Motors", "Hero_MotoCorp", "MRF",
                "Pidilite", "Berger_Paints", "Colgate", "Dabur", "Godrej_CP", "Marico", "Britannia", "Havells", "Voltas", "Crompton"]

equity_sectors = {
    "Financial_Services": 15, "IT": 8, "FMCG": 8, "Pharma": 6, "Auto": 6,
    "Energy": 4, "Metals": 3, "Cement": 2, "Infra": 3, "Telecom": 1, "Realty": 2, "Chemicals": 2
}

eq_idx = 0
for sector, count in equity_sectors.items():
    for i in range(count):
        if eq_idx < len(equity_names):
            instruments.append({
                "product_id": f"INS-{pid:06d}",
                "scheme_name": equity_names[eq_idx],
                "product_type": "Equity",
                "category": sector,
                "sub_category": random.choice(["Large", "Mid", "Small"]),
                "benchmark_index": "NIFTY50",
                "amc_name": "NSE",
                "expense_ratio": 0.0,
                "riskometer": "Very_High",
                "launch_date": str(date(random.randint(2000, 2020), 1, 1)),
                "aum_crore": round(random.lognormvariate(9, 2), 0),
            })
            pid += 1
            eq_idx += 1

# Add FD instruments
fd_issuers = ["SBI_FD", "HDFC_FD", "ICICI_FD", "Bajaj_Finance_FD", "Mahindra_FD", "Shriram_FD", "PNB_FD", "Bank_of_Baroda_FD"]
for issuer in fd_issuers:
    for tenor in ["1Y", "2Y", "3Y", "5Y"]:
        instruments.append({
            "product_id": f"INS-{pid:06d}",
            "scheme_name": f"{issuer}_{tenor}",
            "product_type": "FD",
            "category": "Fixed_Deposit",
            "sub_category": tenor,
            "benchmark_index": "RBI_REPO",
            "amc_name": issuer.replace("_FD",""),
            "expense_ratio": 0.0,
            "riskometer": "Low",
            "launch_date": str(date(2020, 1, 1)),
            "aum_crore": round(random.uniform(500, 5000), 0),
        })
        pid += 1

instruments_df = pl.DataFrame(instruments)
print(f"Instruments generated: {len(instruments_df)}")

# COMMAND ----------

# Write instruments to Delta
write_table(instruments_df, f"{BRONZE}.raw_instruments")
write_table(instruments_df, f"{GOLD}.dim_instrument")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 2. NAV History (Market Data)

# COMMAND ----------

from datetime import date, timedelta

# Generate trading days (exclude weekends)
start_date = date(2023, 1, 2)
end_date = date(2026, 3, 14)
trading_days = []
d = start_date
while d <= end_date:
    if d.weekday() < 5:  # Mon-Fri
        trading_days.append(d)
    d += timedelta(days=1)

print(f"Trading days: {len(trading_days)}")

# Market regime multipliers
def get_regime_return(d, base_annual_return, base_vol):
    """Apply market regimes to daily returns"""
    y, m = d.year, d.month
    # 2023 Q1-Q2: Bull
    if y == 2023 and m <= 6:
        return base_annual_return * 1.5, base_vol * 0.8
    # 2023 Q3: Correction
    elif y == 2023 and m >= 7 and m <= 9:
        return base_annual_return * -0.5, base_vol * 1.5
    # 2024: Steady
    elif y == 2024:
        return base_annual_return * 1.0, base_vol * 1.0
    # 2025 Q1: Sharp correction
    elif y == 2025 and m <= 3:
        return base_annual_return * -1.2, base_vol * 2.0
    # 2025 Q2-Q4: Recovery
    elif y == 2025 and m >= 4:
        return base_annual_return * 1.3, base_vol * 1.2
    # 2026 Q1: Moderate
    else:
        return base_annual_return * 0.8, base_vol * 0.9

# Category return/vol assumptions
cat_params = {
    "Large_Cap": (0.12, 0.15), "Mid_Cap": (0.15, 0.20), "Small_Cap": (0.18, 0.28),
    "Multi_Cap": (0.13, 0.18), "ELSS": (0.14, 0.19), "Flexi_Cap": (0.13, 0.18),
    "Debt_Short_Term": (0.065, 0.02), "Debt_Long_Term": (0.07, 0.05),
    "Liquid": (0.055, 0.005), "Hybrid": (0.10, 0.10),
    "Financial_Services": (0.14, 0.22), "IT": (0.12, 0.20), "FMCG": (0.10, 0.15),
    "Pharma": (0.13, 0.22), "Auto": (0.15, 0.25), "Energy": (0.11, 0.25),
    "Metals": (0.12, 0.30), "Cement": (0.13, 0.22), "Infra": (0.14, 0.25),
    "Telecom": (0.10, 0.20), "Realty": (0.16, 0.30), "Chemicals": (0.14, 0.25),
    "Fixed_Deposit": (0.07, 0.001),
}

nav_rows = []
instruments_list = instruments_df.to_dicts()

# Sample instruments (take every 3rd to keep volume manageable)
sampled_instruments = instruments_list  # Use all for now

for inst in sampled_instruments:
    cat = inst["category"]
    base_return, base_vol = cat_params.get(cat, (0.10, 0.15))

    # Starting NAV
    if inst["product_type"] == "FD":
        start_nav = 100.0
    elif inst["product_type"] == "Equity":
        start_nav = random.uniform(100, 5000)
    else:
        start_nav = random.uniform(10, 500)

    nav = start_nav
    peak_nav = nav
    navs_for_product = []

    for i, td in enumerate(trading_days):
        regime_return, regime_vol = get_regime_return(td, base_return, base_vol)
        dt = 1/252
        daily_return = np.random.normal(regime_return * dt, regime_vol * np.sqrt(dt))

        # FDs are deterministic
        if inst["product_type"] == "FD":
            fd_rate = 0.07 + random.uniform(-0.005, 0.005)
            nav = start_nav * (1 + fd_rate) ** ((i+1)/252)
            daily_return = (nav / (start_nav * (1 + fd_rate) ** (i/252))) - 1 if i > 0 else 0
        else:
            nav = nav * (1 + daily_return)
            nav = max(nav, 1.0)  # Floor

        peak_nav = max(peak_nav, nav)

        # Compute rolling metrics
        navs_for_product.append(nav)

        ret_30d = 0
        vol_30d = 0
        vol_90d = 0
        if len(navs_for_product) >= 30:
            ret_30d = (navs_for_product[-1] / navs_for_product[-30]) - 1
            rets = [(navs_for_product[j]/navs_for_product[j-1])-1 for j in range(max(1,len(navs_for_product)-30), len(navs_for_product))]
            vol_30d = np.std(rets) * np.sqrt(252) if rets else 0
        if len(navs_for_product) >= 90:
            rets90 = [(navs_for_product[j]/navs_for_product[j-1])-1 for j in range(max(1,len(navs_for_product)-90), len(navs_for_product))]
            vol_90d = np.std(rets90) * np.sqrt(252) if rets90 else 0

        drawdown = (peak_nav - nav) / peak_nav if peak_nav > 0 else 0

        nav_rows.append({
            "product_id": inst["product_id"],
            "date": str(td),
            "nav": round(nav, 4),
            "benchmark_nav": round(nav * random.uniform(0.95, 1.05), 4),
            "return_1d": round(daily_return, 6),
            "return_30d": round(ret_30d, 6),
            "volatility_30d": round(vol_30d, 4),
            "volatility_90d": round(vol_90d, 4),
            "drawdown_from_peak": round(drawdown, 4),
        })

print(f"NAV history rows: {len(nav_rows)}")

# COMMAND ----------

# Write NAV history
nav_df = pl.DataFrame(nav_rows)
write_table(nav_df, f"{BRONZE}.raw_nav_history")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 3. Sector Mappings

# COMMAND ----------

sectors = ["Financial_Services", "IT", "FMCG", "Pharma", "Auto", "Energy", "Metals", "Cement", "Infra", "Telecom", "Realty", "Chemicals"]
cap_buckets = ["Large", "Mid", "Small"]

sector_rows = []
for inst in instruments_list:
    if inst["product_type"] == "FD":
        sector_rows.append({"product_id": inst["product_id"], "sector": "Fixed_Income", "weight": 1.0, "market_cap_bucket": "NA"})
        continue

    if inst["product_type"] == "Equity":
        sector_rows.append({
            "product_id": inst["product_id"],
            "sector": inst["category"],
            "weight": 1.0,
            "market_cap_bucket": inst["sub_category"]
        })
        continue

    # MF: distribute across 3-5 sectors
    n_sectors = random.randint(3, 5)
    chosen = random.sample(sectors, n_sectors)
    weights = np.random.dirichlet(np.ones(n_sectors))
    for s, w in zip(chosen, weights):
        sector_rows.append({
            "product_id": inst["product_id"],
            "sector": s,
            "weight": round(float(w), 4),
            "market_cap_bucket": random.choice(cap_buckets),
        })

sector_df = pl.DataFrame(sector_rows)
write_table(sector_df, f"{BRONZE}.raw_sector_mappings")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 4. Customers

# COMMAND ----------

NUM_CUSTOMERS = 50000  # Reduced for faster generation; scale up as needed

cities_data = {
    # Tier 1
    "Mumbai": ("Maharashtra", "400001", 1), "Bengaluru": ("Karnataka", "560001", 1),
    "Delhi": ("Delhi", "110001", 1), "Hyderabad": ("Telangana", "500001", 1),
    "Pune": ("Maharashtra", "411001", 1), "Chennai": ("Tamil Nadu", "600001", 1),
    "Kolkata": ("West Bengal", "700001", 1), "Ahmedabad": ("Gujarat", "380001", 1),
    # Tier 2
    "Jaipur": ("Rajasthan", "302001", 2), "Lucknow": ("Uttar Pradesh", "226001", 2),
    "Indore": ("Madhya Pradesh", "452001", 2), "Chandigarh": ("Chandigarh", "160001", 2),
    "Coimbatore": ("Tamil Nadu", "641001", 2), "Kochi": ("Kerala", "682001", 2),
    "Nagpur": ("Maharashtra", "440001", 2), "Vadodara": ("Gujarat", "390001", 2),
    "Visakhapatnam": ("Andhra Pradesh", "530001", 2), "Bhopal": ("Madhya Pradesh", "462001", 2),
    "Patna": ("Bihar", "800001", 2), "Thiruvananthapuram": ("Kerala", "695001", 2),
    "Mysuru": ("Karnataka", "570001", 2), "Noida": ("Uttar Pradesh", "201301", 2),
    "Gurgaon": ("Haryana", "122001", 2), "Surat": ("Gujarat", "395001", 2),
    # Tier 3
    "Dehradun": ("Uttarakhand", "248001", 3), "Ranchi": ("Jharkhand", "834001", 3),
    "Raipur": ("Chhattisgarh", "492001", 3), "Guwahati": ("Assam", "781001", 3),
    "Bhubaneswar": ("Odisha", "751001", 3), "Mangaluru": ("Karnataka", "575001", 3),
    "Varanasi": ("Uttar Pradesh", "221001", 3), "Agra": ("Uttar Pradesh", "282001", 3),
    "Aurangabad": ("Maharashtra", "431001", 3), "Jodhpur": ("Rajasthan", "342001", 3),
    "Rajkot": ("Gujarat", "360001", 3), "Hubli": ("Karnataka", "580001", 3),
    "Trichy": ("Tamil Nadu", "620001", 3), "Salem": ("Tamil Nadu", "636001", 3),
    "Jalandhar": ("Punjab", "144001", 3), "Vijayawada": ("Andhra Pradesh", "520001", 3),
}

tier_weights = {1: 0.40, 2: 0.35, 3: 0.25}
city_list_by_tier = {t: [(c, d) for c, d in cities_data.items() if d[2] == t] for t in [1,2,3]}

indian_first_names_m = ["Aarav","Vivaan","Aditya","Vihaan","Arjun","Reyansh","Sai","Arnav","Dhruv","Kabir","Rohan","Raj","Amit","Vikram","Suresh","Rahul","Karthik","Pranav","Nikhil","Ashwin","Deepak","Gaurav","Harish","Ishaan","Jayesh","Krishna","Lakshman","Manish","Naveen","Om"]
indian_first_names_f = ["Aadhya","Ananya","Diya","Isha","Kavya","Myra","Priya","Riya","Sara","Tara","Neha","Pooja","Shreya","Meera","Anu","Bhavya","Chitra","Divya","Esha","Fatima","Gayatri","Hema","Ira","Jaya","Kamala","Lata","Maya","Nandini","Padma","Radha"]
indian_last_names = ["Sharma","Patel","Singh","Kumar","Gupta","Mehta","Joshi","Shah","Nair","Iyer","Reddy","Rao","Das","Chatterjee","Mukherjee","Banerjee","Verma","Mishra","Pandey","Agarwal","Sinha","Jain","Malhotra","Kapoor","Khanna","Bose","Dutta","Pillai","Menon","Nambiar"]

occupation_weights = {"Salaried": 0.55, "Self_Employed": 0.20, "Professional": 0.15, "Student": 0.05, "Retired": 0.05}
income_bands = ["Below_5L", "5L_to_10L", "10L_to_25L", "25L_to_50L", "Above_50L"]
income_weights_base = [0.15, 0.30, 0.30, 0.15, 0.10]
referral_sources = ["Organic", "Referral", "Digital_Ads", "Partner", "Offline"]
referral_weights = [0.40, 0.25, 0.20, 0.10, 0.05]

customers = []
for i in range(NUM_CUSTOMERS):
    cid = f"C-{i+100001:06d}"
    gender = random.choices(["M", "F", "O"], weights=[0.55, 0.43, 0.02])[0]

    if gender == "M":
        first = random.choice(indian_first_names_m)
    else:
        first = random.choice(indian_first_names_f)
    last = random.choice(indian_last_names)

    age = max(18, min(75, int(np.random.normal(35, 10))))
    dob = date(2026 - age, random.randint(1,12), random.randint(1,28))

    # City selection with tier weighting
    tier = random.choices([1,2,3], weights=[tier_weights[1], tier_weights[2], tier_weights[3]])[0]
    city_name, city_info = random.choice(city_list_by_tier[tier])

    # Income correlated with age and tier
    age_income_shift = 0.1 if age > 40 else (-0.1 if age < 25 else 0)
    tier_income_shift = 0.1 if tier == 1 else (-0.05 if tier == 3 else 0)
    adjusted_weights = [max(0.01, w + (age_income_shift if j >= 2 else -age_income_shift/2) + (tier_income_shift if j >= 2 else -tier_income_shift/2)) for j, w in enumerate(income_weights_base)]
    income = random.choices(income_bands, weights=adjusted_weights)[0]

    # Risk profile correlated with age
    if age < 30:
        risk = random.choices(["Conservative", "Moderate", "Aggressive"], weights=[0.10, 0.35, 0.55])[0]
    elif age < 45:
        risk = random.choices(["Conservative", "Moderate", "Aggressive"], weights=[0.20, 0.50, 0.30])[0]
    else:
        risk = random.choices(["Conservative", "Moderate", "Aggressive"], weights=[0.45, 0.40, 0.15])[0]

    risk_score_map = {"Conservative": (1,4), "Moderate": (4,7), "Aggressive": (7,10)}
    risk_score = random.randint(*risk_score_map[risk])

    occupation = random.choices(list(occupation_weights.keys()), weights=list(occupation_weights.values()))[0]

    # Onboarding date: growth acceleration in 2025
    if random.random() < 0.4:
        onboard = date(2025, random.randint(1,12), random.randint(1,28))
    elif random.random() < 0.6:
        onboard = date(2024, random.randint(1,12), random.randint(1,28))
    else:
        onboard = date(2023, random.randint(1,12), random.randint(1,28))

    kyc = random.choices(["Active", "Pending", "Failed", "Expired"], weights=[0.92, 0.04, 0.02, 0.02])[0]

    customers.append({
        "customer_id": cid,
        "first_name": first,
        "last_name": last,
        "gender": gender,
        "date_of_birth": str(dob),
        "age": age,
        "phone": f"9{random.randint(100000000, 999999999)}",
        "email": f"{first.lower()}.{last.lower()}{random.randint(1,999)}@{random.choice(['gmail.com','yahoo.co.in','outlook.com','hotmail.com'])}",
        "city": city_name,
        "state": city_info[0],
        "pin_code": city_info[1],
        "city_tier": tier,
        "occupation": occupation,
        "income_band": income,
        "risk_profile": risk,
        "risk_score": risk_score,
        "onboarding_date": str(onboard),
        "kyc_status": kyc,
        "segment": "Starter",  # Will update after holdings
        "is_active": random.random() < 0.78,
        "referral_source": random.choices(referral_sources, weights=referral_weights)[0],
    })

customers_df = pl.DataFrame(customers)
write_table(customers_df, f"{BRONZE}.raw_customers")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 5. Goals

# COMMAND ----------

goal_types = {
    "Retirement": {"target_range": (5000000, 50000000), "tenure_range": (10, 30)},
    "Education": {"target_range": (1000000, 5000000), "tenure_range": (3, 18)},
    "House_Purchase": {"target_range": (2000000, 20000000), "tenure_range": (3, 15)},
    "Wealth_Creation": {"target_range": (500000, 10000000), "tenure_range": (5, 20)},
    "Emergency": {"target_range": (200000, 2000000), "tenure_range": (1, 5)},
}
goal_type_weights = [0.30, 0.25, 0.20, 0.15, 0.10]
goal_statuses = ["Active", "Achieved", "Abandoned"]
goal_status_weights = [0.85, 0.08, 0.07]

goals = []
gid = 1
for cust in customers:
    n_goals = random.choices([1, 2, 3, 4], weights=[0.30, 0.40, 0.20, 0.10])[0]
    onboard = datetime.strptime(cust["onboarding_date"], "%Y-%m-%d").date()

    for _ in range(n_goals):
        gt = random.choices(list(goal_types.keys()), weights=goal_type_weights)[0]
        info = goal_types[gt]
        target = round(random.uniform(*info["target_range"]), 0)
        tenure = random.randint(*info["tenure_range"])
        start = onboard + timedelta(days=random.randint(0, 180))
        target_date = start + timedelta(days=tenure * 365)

        # Current value based on elapsed time
        elapsed_pct = min(1.0, (date(2026, 3, 14) - start).days / (tenure * 365))
        current = round(target * elapsed_pct * random.uniform(0.5, 1.1), 0)

        monthly_sip = round(target / (tenure * 12) * random.uniform(0.7, 1.0), 0)

        goal_risk = "Aggressive" if tenure > 10 else ("Moderate" if tenure > 5 else "Conservative")

        goals.append({
            "goal_id": f"G-{gid:08d}",
            "customer_id": cust["customer_id"],
            "goal_type": gt,
            "target_amount": target,
            "current_value": current,
            "start_date": str(start),
            "target_date": str(target_date),
            "monthly_sip": monthly_sip,
            "funding_mode": random.choices(["SIP", "Mixed", "Lumpsum"], weights=[0.70, 0.25, 0.05])[0],
            "goal_risk_profile": goal_risk,
            "status": random.choices(goal_statuses, weights=goal_status_weights)[0],
        })
        gid += 1

goals_df = pl.DataFrame(goals)
write_table(goals_df, f"{BRONZE}.raw_goals")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 6. Transactions

# COMMAND ----------

# Build NAV lookup for transaction pricing
nav_lookup = {}
for row in nav_rows:
    key = (row["product_id"], row["date"])
    nav_lookup[key] = row["nav"]

# Get instrument IDs by type
mf_ids = [i["product_id"] for i in instruments_list if i["product_type"] == "Mutual_Fund"]
eq_ids = [i["product_id"] for i in instruments_list if i["product_type"] == "Equity"]
fd_ids = [i["product_id"] for i in instruments_list if i["product_type"] == "FD"]
inst_name_map = {i["product_id"]: i["scheme_name"] for i in instruments_list}

def get_nav_for_date(product_id, txn_date):
    key = (product_id, str(txn_date))
    if key in nav_lookup:
        return nav_lookup[key]
    # Find nearest previous
    for offset in range(1, 10):
        prev = txn_date - timedelta(days=offset)
        key2 = (product_id, str(prev))
        if key2 in nav_lookup:
            return nav_lookup[key2]
    return 100.0  # fallback

income_amount_map = {
    "Below_5L": (500, 5000), "5L_to_10L": (1000, 15000),
    "10L_to_25L": (2000, 30000), "25L_to_50L": (5000, 50000), "Above_50L": (10000, 100000)
}

transactions = []
txn_id = 1

for ci, cust in enumerate(customers):
    if ci % 10000 == 0:
        print(f"  Processing customer {ci}/{len(customers)}...")

    if cust["kyc_status"] in ("Failed", "Pending"):
        continue  # No transactions for non-KYC customers

    onboard = datetime.strptime(cust["onboarding_date"], "%Y-%m-%d").date()
    risk = cust["risk_profile"]
    income = cust["income_band"]
    sip_range = income_amount_map.get(income, (1000, 10000))

    # Number of products per customer
    n_products = random.choices([2, 3, 4, 5, 6, 8], weights=[0.15, 0.25, 0.25, 0.20, 0.10, 0.05])[0]

    # Product selection based on risk profile
    if risk == "Aggressive":
        product_pool = random.sample(mf_ids[:100], min(n_products-1, 5)) + random.sample(eq_ids[:30], min(2, len(eq_ids)))
    elif risk == "Moderate":
        product_pool = random.sample(mf_ids[:150], min(n_products, 5)) + random.sample(fd_ids[:10], 1)
    else:
        product_pool = random.sample(mf_ids[100:], min(n_products-1, 4)) + random.sample(fd_ids, min(2, len(fd_ids)))

    product_pool = product_pool[:n_products]

    # Generate SIP + lumpsum transactions
    current_date = onboard
    end = date(2026, 3, 14)

    # SIP for 1-3 products
    sip_products = random.sample(product_pool, min(random.randint(1, 3), len(product_pool)))

    while current_date <= end:
        # SIP transactions (monthly, 1st-10th)
        if current_date.day <= 10 and current_date.day >= 1:
            for sp in sip_products:
                if random.random() < 0.95:  # 95% adherence
                    sip_amount = round(random.uniform(*sip_range), 0)
                    nav = get_nav_for_date(sp, current_date)
                    transactions.append({
                        "txn_id": f"TXN-{txn_id:010d}",
                        "customer_id": cust["customer_id"],
                        "product_type": "Mutual_Fund" if sp.startswith("INS-0000") or sp in mf_ids else ("Equity" if sp in eq_ids else "FD"),
                        "product_id": sp,
                        "scheme_name": inst_name_map.get(sp, "Unknown"),
                        "txn_type": "SIP",
                        "txn_ts": str(datetime(current_date.year, current_date.month, current_date.day, random.randint(9, 15), random.randint(0, 59))),
                        "amount": sip_amount,
                        "nav": round(nav, 4),
                        "units": round(sip_amount / nav, 4),
                        "channel": random.choices(["App", "Web", "API"], weights=[0.65, 0.25, 0.10])[0],
                        "broker_code": None,
                        "source_of_funds": random.choices(["Savings_Account", "NRE_Account", "Current_Account"], weights=[0.80, 0.05, 0.15])[0],
                        "source_of_funds_flag": random.choices(["Normal", "Review", "Suspicious"], weights=[0.96, 0.03, 0.01])[0],
                    })
                    txn_id += 1

        # Occasional lumpsum (monthly chance)
        if current_date.day == 15 and random.random() < 0.08:
            lump_product = random.choice(product_pool)
            lump_amount = round(random.lognormvariate(math.log(sip_range[1] * 5), 0.8), 0)

            # March spike (tax saving)
            if current_date.month == 3:
                lump_amount *= random.uniform(1.5, 3.0)

            nav = get_nav_for_date(lump_product, current_date)
            ptype = "Mutual_Fund" if lump_product in mf_ids else ("Equity" if lump_product in eq_ids else "FD")
            transactions.append({
                "txn_id": f"TXN-{txn_id:010d}",
                "customer_id": cust["customer_id"],
                "product_type": ptype,
                "product_id": lump_product,
                "scheme_name": inst_name_map.get(lump_product, "Unknown"),
                "txn_type": "BUY",
                "txn_ts": str(datetime(current_date.year, current_date.month, current_date.day, random.randint(9, 15), random.randint(0, 59))),
                "amount": round(lump_amount, 0),
                "nav": round(nav, 4),
                "units": round(lump_amount / nav, 4),
                "channel": random.choices(["App", "Web"], weights=[0.60, 0.40])[0],
                "broker_code": None,
                "source_of_funds": "Savings_Account",
                "source_of_funds_flag": "Normal",
            })
            txn_id += 1

        # Occasional redemption
        if current_date.day == 20 and random.random() < 0.03:
            red_product = random.choice(product_pool)
            nav = get_nav_for_date(red_product, current_date)
            red_amount = round(random.uniform(sip_range[0] * 2, sip_range[1] * 10), 0)
            ptype = "Mutual_Fund" if red_product in mf_ids else ("Equity" if red_product in eq_ids else "FD")
            transactions.append({
                "txn_id": f"TXN-{txn_id:010d}",
                "customer_id": cust["customer_id"],
                "product_type": ptype,
                "product_id": red_product,
                "scheme_name": inst_name_map.get(red_product, "Unknown"),
                "txn_type": "REDEEM",
                "txn_ts": str(datetime(current_date.year, current_date.month, current_date.day, random.randint(9, 15), random.randint(0, 59))),
                "amount": round(red_amount, 0),
                "nav": round(nav, 4),
                "units": round(red_amount / nav, 4),
                "channel": "App",
                "broker_code": None,
                "source_of_funds": "NA",
                "source_of_funds_flag": "Normal",
            })
            txn_id += 1

        current_date += timedelta(days=1)

    # Cap to prevent memory issues
    if len(transactions) > 2000000:
        break

print(f"Transactions generated: {len(transactions)}")

# COMMAND ----------

# Write transactions
txn_df = pl.DataFrame(transactions)
write_table(txn_df, f"{BRONZE}.raw_transactions")
write_table(txn_df, f"{GOLD}.fact_transactions")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 7. Holdings Snapshots (Monthly)

# COMMAND ----------

# Compute monthly holdings from transactions
from collections import defaultdict

# Build per-customer, per-product running totals
portfolio = defaultdict(lambda: defaultdict(lambda: {"units": 0.0, "total_cost": 0.0}))

for txn in transactions:
    cid = txn["customer_id"]
    pid = txn["product_id"]
    units = txn["units"]
    amount = txn["amount"]

    if txn["txn_type"] in ("BUY", "SIP"):
        portfolio[cid][pid]["units"] += units
        portfolio[cid][pid]["total_cost"] += amount
    elif txn["txn_type"] == "REDEEM":
        portfolio[cid][pid]["units"] = max(0, portfolio[cid][pid]["units"] - units)
        if portfolio[cid][pid]["units"] > 0:
            cost_per_unit = portfolio[cid][pid]["total_cost"] / (portfolio[cid][pid]["units"] + units) if (portfolio[cid][pid]["units"] + units) > 0 else 0
            portfolio[cid][pid]["total_cost"] = cost_per_unit * portfolio[cid][pid]["units"]

# Generate monthly snapshots for last 12 months
snapshot_dates = []
for m in range(12):
    sd = date(2026, 3, 1) - timedelta(days=30 * m)
    sd = date(sd.year, sd.month, 28)  # End of month approx
    snapshot_dates.append(sd)

# Sector lookup
sector_lookup = {}
for sr in sector_rows:
    if sr["product_id"] not in sector_lookup:
        sector_lookup[sr["product_id"]] = sr["sector"]

# Instrument risk lookup
inst_risk = {i["product_id"]: i["riskometer"] for i in instruments_list}
risk_score_map = {"Low": 1, "Low_to_Moderate": 2, "Moderate": 3, "Moderately_High": 4, "High": 5, "Very_High": 6}

holdings = []
for sd in snapshot_dates:
    for cid, prods in portfolio.items():
        for pid, data in prods.items():
            if data["units"] <= 0:
                continue

            nav = get_nav_for_date(pid, sd)
            market_value = data["units"] * nav
            avg_cost = data["total_cost"] / data["units"] if data["units"] > 0 else 0
            pnl = market_value - data["total_cost"]
            pnl_pct = pnl / data["total_cost"] if data["total_cost"] > 0 else 0

            ptype = "Mutual_Fund"
            if pid in [i["product_id"] for i in instruments_list if i["product_type"] == "Equity"]:
                ptype = "Equity"
            elif pid in [i["product_id"] for i in instruments_list if i["product_type"] == "FD"]:
                ptype = "FD"

            holdings.append({
                "snapshot_date": str(sd),
                "customer_id": cid,
                "product_type": ptype,
                "product_id": pid,
                "units": round(data["units"], 4),
                "avg_cost": round(avg_cost, 4),
                "market_value": round(market_value, 2),
                "unrealized_pnl": round(pnl, 2),
                "unrealized_pnl_pct": round(pnl_pct, 4),
                "sector": sector_lookup.get(pid, "Other"),
                "risk_score": float(risk_score_map.get(inst_risk.get(pid, "Moderate"), 3)),
            })

print(f"Holdings rows: {len(holdings)}")

# COMMAND ----------

holdings_df = pl.DataFrame(holdings)
write_table(holdings_df, f"{BRONZE}.raw_holdings")
write_table(holdings_df, f"{GOLD}.fact_holdings_snapshot")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 8. KYC Events & Documents

# COMMAND ----------

kyc_events = []
kyc_docs = []
kid = 1
did = 1

event_types_seq = ["Application", "Doc_Upload", "CKYC_Check", "Video_KYC", "Verification_Complete"]
channels = ["App", "Web", "Assisted"]
channel_weights = [0.60, 0.25, 0.15]
doc_types = ["PAN", "Aadhaar", "Passport", "Voter_ID", "DL"]
doc_weights = [0.40, 0.35, 0.05, 0.10, 0.10]
failure_reasons = ["Document_Mismatch", "Blurry_Image", "Name_Mismatch", "PAN_Invalid", "Address_Mismatch", "Liveness_Fail"]

for cust in customers:
    onboard = datetime.strptime(cust["onboarding_date"], "%Y-%m-%d")
    channel = random.choices(channels, weights=channel_weights)[0]

    # Generate KYC journey
    current_ts = onboard
    is_failed = cust["kyc_status"] == "Failed"
    is_repeat_failure = random.random() < 0.02  # 2% repeat failures

    n_attempts = 3 if is_repeat_failure else 1

    for attempt in range(n_attempts):
        for j, evt in enumerate(event_types_seq):
            current_ts += timedelta(minutes=random.randint(5, 120))

            if evt == "Verification_Complete":
                if is_failed and attempt == n_attempts - 1:
                    vstatus = "Failed"
                    freason = random.choice(failure_reasons)
                else:
                    vstatus = "Success"
                    freason = None
            else:
                vstatus = "Success" if random.random() < 0.95 else "Failed"
                freason = random.choice(failure_reasons) if vstatus == "Failed" else None

            proc_time = int(np.random.lognormal(2.5, 0.5)) if channel != "Assisted" else int(np.random.lognormal(3.5, 0.5))

            kyc_events.append({
                "kyc_id": f"KYC-{kid:08d}",
                "customer_id": cust["customer_id"],
                "event_type": evt,
                "event_ts": str(current_ts),
                "kyc_channel": channel,
                "verification_status": vstatus,
                "failure_reason": freason,
                "reviewer_id": f"REV-{random.randint(1,20):03d}" if random.random() < 0.1 else None,
                "processing_time_mins": proc_time,
            })
            kid += 1

            if vstatus == "Failed" and evt != "Verification_Complete":
                break  # Journey stops on failure

    # KYC documents
    n_docs = random.randint(2, 3)
    doc_ts = onboard
    for _ in range(n_docs):
        doc_type = random.choices(doc_types, weights=doc_weights)[0]
        doc_ts += timedelta(minutes=random.randint(1, 30))

        kyc_docs.append({
            "doc_id": f"DOC-{did:08d}",
            "customer_id": cust["customer_id"],
            "doc_type": doc_type,
            "upload_ts": str(doc_ts),
            "status": random.choices(["Verified", "Rejected", "Pending"], weights=[0.90, 0.06, 0.04])[0],
            "masked_doc_number": f"{''.join(random.choices(string.ascii_uppercase, k=4))}****{''.join(random.choices(string.digits, k=4))}",
            "issuing_authority": {"PAN": "Income_Tax", "Aadhaar": "UIDAI", "Passport": "Passport_Office", "Voter_ID": "ECI", "DL": "RTO"}.get(doc_type, "Unknown"),
            "expiry_date": str(date(2030, random.randint(1,12), 1)) if doc_type in ("Passport", "DL") else None,
        })
        did += 1

kyc_ev_df = pl.DataFrame(kyc_events)
write_table(kyc_ev_df, f"{BRONZE}.raw_kyc_events")

kyc_doc_df = pl.DataFrame(kyc_docs)
write_table(kyc_doc_df, f"{BRONZE}.raw_kyc_documents_meta")

print(f"KYC events: {len(kyc_events)}, KYC docs: {len(kyc_docs)}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 9. AML Alerts

# COMMAND ----------

alert_types = ["Rapid_Inflows", "Structuring", "Round_Tripping", "Geographic_Anomaly", "PEP_Linked", "High_Risk_Sector", "Dormant_Reactivation"]
alert_type_weights = [0.30, 0.20, 0.15, 0.10, 0.10, 0.10, 0.05]
severities = ["LOW", "MEDIUM", "HIGH", "CRITICAL"]
severity_weights = [0.40, 0.35, 0.20, 0.05]
statuses = ["Open", "Under_Review", "Closed_No_Action", "Closed_Action_Taken", "Escalated"]
status_weights = [0.15, 0.10, 0.50, 0.20, 0.05]
closure_reasons = ["Legitimate_Activity", "Policy_Adjusted", "Enhanced_Monitoring", "STR_Filed", "Account_Restricted"]

rule_map = {
    "Rapid_Inflows": ("RULE-001", "Monthly inflow exceeds 10x 12-month average"),
    "Structuring": ("RULE-002", "Multiple transactions below 10L threshold within 30 days"),
    "Round_Tripping": ("RULE-003", "Buy-then-immediate-redeem pattern across related funds"),
    "Geographic_Anomaly": ("RULE-004", "Transactions from unusual geographic locations"),
    "PEP_Linked": ("RULE-005", "Name match against PEP database"),
    "High_Risk_Sector": ("RULE-006", "Large exposure to high-risk sectors"),
    "Dormant_Reactivation": ("RULE-007", "Reactivation after 12+ months dormancy with large transaction"),
}

alerts = []
active_customers = [c["customer_id"] for c in customers if c["kyc_status"] == "Active"]

for yr in [2023, 2024, 2025, 2026]:
    n_alerts = 5000 if yr < 2026 else 1500
    for _ in range(n_alerts):
        atype = random.choices(alert_types, weights=alert_type_weights)[0]
        sev = random.choices(severities, weights=severity_weights)[0]
        status = random.choices(statuses, weights=status_weights)[0]

        gen_ts = datetime(yr, random.randint(1, 12 if yr < 2026 else 3), random.randint(1, 28), random.randint(8, 18))

        closure_ts = None
        closure_reason = None
        if status.startswith("Closed") or status == "Escalated":
            days_to_close = {"LOW": 3, "MEDIUM": 7, "HIGH": 14, "CRITICAL": 21}.get(sev, 7)
            closure_ts = str(gen_ts + timedelta(days=random.randint(1, days_to_close * 2)))
            closure_reason = random.choice(closure_reasons)

        rule_id, rule_desc = rule_map[atype]

        alerts.append({
            "alert_id": f"AML-{yr}-{len(alerts)+1:04d}",
            "customer_id": random.choice(active_customers),
            "alert_type": atype,
            "generated_ts": str(gen_ts),
            "severity": sev,
            "rule_id": rule_id,
            "rule_description": rule_desc,
            "status": status,
            "closure_ts": closure_ts,
            "closure_reason": closure_reason,
            "reviewer_id": f"REV-{random.randint(1,20):03d}",
        })

alerts_df = pl.DataFrame(alerts)
write_table(alerts_df, f"{BRONZE}.raw_alerts")
# Also write to gold with resolution_days
alerts_gold = []
for a in alerts:
    ag = dict(a)
    if a["closure_ts"] and a["generated_ts"]:
        try:
            g = datetime.strptime(a["generated_ts"][:19], "%Y-%m-%d %H:%M:%S")
            c = datetime.strptime(a["closure_ts"][:19], "%Y-%m-%d %H:%M:%S")
            ag["resolution_days"] = round((c - g).total_seconds() / 86400, 1)
        except:
            ag["resolution_days"] = None
    else:
        ag["resolution_days"] = None
    alerts_gold.append(ag)

write_table(pl.DataFrame(alerts_gold), f"{GOLD}.agg_aml_alerts")
print(f"Alerts generated: {len(alerts)}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 10. Risk Limits

# COMMAND ----------

risk_limits = []
lid = 1
sectors_for_limits = ["Financial_Services", "IT", "FMCG", "Pharma", "Auto", "Energy", "Metals", "Small_Cap", "Mid_Cap"]
for sect in sectors_for_limits:
    for metric, threshold, warning in [("Concentration_Pct", 35.0, 30.0), ("Volatility_30d", 22.0, 18.0)]:
        current = round(random.uniform(warning * 0.7, threshold * 1.1), 1)
        breach = "BREACH" if current > threshold else ("WARNING" if current > warning else "OK")
        risk_limits.append({
            "limit_id": f"LIM-{lid:03d}",
            "dimension_type": "Sector",
            "dimension_value": sect,
            "metric": metric,
            "limit_threshold": threshold,
            "warning_threshold": warning,
            "breach_level": breach,
            "current_value": current,
            "last_checked_ts": str(datetime(2026, 3, 14, 6, 0)),
        })
        lid += 1

# Product-level limits
for cat in ["Small_Cap", "Mid_Cap", "ELSS", "Hybrid"]:
    current = round(random.uniform(8, 13), 1)
    risk_limits.append({
        "limit_id": f"LIM-{lid:03d}",
        "dimension_type": "Product_Type",
        "dimension_value": cat,
        "metric": "Single_Stock_Pct",
        "limit_threshold": 10.0,
        "warning_threshold": 8.0,
        "breach_level": "BREACH" if current > 10 else ("WARNING" if current > 8 else "OK"),
        "current_value": current,
        "last_checked_ts": str(datetime(2026, 3, 14, 6, 0)),
    })
    lid += 1

write_table(pl.DataFrame(risk_limits), f"{BRONZE}.raw_risk_limits")
print(f"Risk limits: {len(risk_limits)}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 11. App Events (Behavioral)

# COMMAND ----------

event_types = ["Page_View", "Button_Click", "Search", "SIP_Calculator", "Transaction_Init", "KYC_Step", "Error"]
event_type_weights = [0.50, 0.25, 0.10, 0.05, 0.05, 0.03, 0.02]
pages = ["Dashboard", "Portfolio", "Explore_Funds", "Fund_Detail", "SIP_Calculator", "KYC", "Profile", "Goals", "Transactions"]
page_weights = [0.25, 0.20, 0.15, 0.12, 0.08, 0.05, 0.05, 0.05, 0.05]
platforms = ["Android", "iOS", "Web"]
platform_weights = [0.65, 0.30, 0.05]

app_events = []
eid = 1
# Sample 20K customers for events
event_customers = random.sample(customers, min(20000, len(customers)))

for cust in event_customers:
    onboard = datetime.strptime(cust["onboarding_date"], "%Y-%m-%d")
    n_sessions = random.randint(10, 100)

    for _ in range(n_sessions):
        session_date = onboard + timedelta(days=random.randint(0, (datetime(2026,3,14) - onboard).days))
        session_hour = random.choices(range(6, 24), weights=[1,2,3,5,5,4,3,3,4,5,6,8,10,10,8,5,3,2])[0]
        session_id = f"SES-{eid:012d}"
        n_events = random.randint(2, 8)
        platform = random.choices(platforms, weights=platform_weights)[0]

        for ev in range(n_events):
            app_events.append({
                "event_id": f"EVT-{eid:012d}",
                "customer_id": cust["customer_id"],
                "event_ts": str(datetime(session_date.year, session_date.month, session_date.day, session_hour, random.randint(0,59), random.randint(0,59))),
                "platform": platform,
                "event_type": random.choices(event_types, weights=event_type_weights)[0],
                "page_name": random.choices(pages, weights=page_weights)[0],
                "referrer": random.choice(pages) if random.random() < 0.7 else None,
                "campaign_id": f"CAMP-{random.randint(1,50):03d}" if random.random() < 0.2 else None,
                "session_id": session_id,
                "time_on_page_sec": max(1, int(np.random.lognormal(3.2, 0.8))),
                "scroll_depth_pct": random.randint(10, 100),
            })
            eid += 1

    if len(app_events) > 1500000:
        break

app_ev_df = pl.DataFrame(app_events)
write_table(app_ev_df, f"{BRONZE}.raw_app_events")
print(f"App events: {len(app_events)}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## 12. Gold Aggregations

# COMMAND ----------

# dim_customer (Gold) - with segment computed from holdings
cust_aum = defaultdict(float)
for h in holdings:
    if h["snapshot_date"] == str(snapshot_dates[0]):  # Latest snapshot
        cust_aum[h["customer_id"]] += h["market_value"]

gold_customers = []
for cust in customers:
    aum = cust_aum.get(cust["customer_id"], 0)
    if aum > 2500000:
        segment = "HNI"
    elif aum > 1000000:
        segment = "Premium"
    elif aum > 100000:
        segment = "Regular"
    else:
        segment = "Starter"

    gc = dict(cust)
    del gc["phone"]
    del gc["email"]
    del gc["pin_code"]
    gc["segment"] = segment
    gc["effective_from"] = gc["onboarding_date"] + " 00:00:00"
    gc["effective_to"] = None
    gc["is_current"] = True
    gold_customers.append(gc)

write_table(pl.DataFrame(gold_customers), f"{GOLD}.dim_customer")
print(f"Gold dim_customer: {len(gold_customers)}")

# COMMAND ----------

# agg_aum_daily
aum_agg = defaultdict(lambda: {"total_aum": 0, "customer_count": 0})
for h in holdings:
    # Get customer info
    cid = h["customer_id"]
    cust_info = None
    for gc in gold_customers:
        if gc["customer_id"] == cid:
            cust_info = gc
            break
    if not cust_info:
        continue

    key = (h["snapshot_date"], cust_info["city_tier"], cust_info["segment"], h["product_type"], cust_info["risk_profile"])
    aum_agg[key]["total_aum"] += h["market_value"]
    aum_agg[key]["customer_count"] += 1

aum_rows = []
for (sd, ct, seg, pt, rp), vals in aum_agg.items():
    aum_rows.append({
        "snapshot_date": sd,
        "city_tier": ct,
        "segment": seg,
        "product_type": pt,
        "risk_profile": rp,
        "total_aum": round(vals["total_aum"], 2),
        "total_aum_crore": round(vals["total_aum"] / 1e7, 2),
        "customer_count": vals["customer_count"],
        "avg_aum_per_customer": round(vals["total_aum"] / max(vals["customer_count"], 1), 2),
    })

write_table(pl.DataFrame(aum_rows), f"{GOLD}.agg_aum_daily")
print(f"AUM aggregations: {len(aum_rows)}")

# COMMAND ----------

# agg_risk_metrics
risk_metrics = []
sectors_unique = list(set(sr["sector"] for sr in sector_rows))
for sect in sectors_unique:
    risk_metrics.append({
        "calc_date": "2026-03-14",
        "dimension_type": "Sector",
        "dimension_value": sect,
        "var_95_1d": round(random.uniform(50, 500), 2),
        "var_99_1d": round(random.uniform(80, 800), 2),
        "volatility_30d": round(random.uniform(0.05, 0.35), 4),
        "max_drawdown_1y": round(random.uniform(0.05, 0.25), 4),
        "concentration_hhi": round(random.uniform(0.05, 0.40), 4),
        "total_exposure_crore": round(random.uniform(500, 10000), 2),
    })

# By product type
for pt in ["Mutual_Fund", "Equity", "FD"]:
    risk_metrics.append({
        "calc_date": "2026-03-14",
        "dimension_type": "Product_Type",
        "dimension_value": pt,
        "var_95_1d": round(random.uniform(100, 1000), 2),
        "var_99_1d": round(random.uniform(200, 1500), 2),
        "volatility_30d": round(random.uniform(0.03, 0.25), 4),
        "max_drawdown_1y": round(random.uniform(0.03, 0.20), 4),
        "concentration_hhi": round(random.uniform(0.10, 0.50), 4),
        "total_exposure_crore": round(random.uniform(1000, 20000), 2),
    })

write_table(pl.DataFrame(risk_metrics), f"{GOLD}.agg_risk_metrics")
print(f"Risk metrics: {len(risk_metrics)}")

# COMMAND ----------

# agg_personalization
segments = ["HNI", "Premium", "Regular", "Starter"]
risk_profiles = ["Conservative", "Moderate", "Aggressive"]

pers_rows = []
for seg in segments:
    for rp in risk_profiles:
        eligible = random.randint(5000, 50000)
        scored = int(eligible * random.uniform(0.7, 0.9))
        recommended = int(scored * random.uniform(0.6, 0.85))
        viewed = int(recommended * random.uniform(0.25, 0.45))
        acted = int(viewed * random.uniform(0.25, 0.45))

        pers_rows.append({
            "calc_date": "2026-03-14",
            "segment": seg,
            "risk_profile": rp,
            "eligible_count": eligible,
            "scored_count": scored,
            "recommended_count": recommended,
            "viewed_count": viewed,
            "acted_count": acted,
            "sip_suggested": int(recommended * 0.6),
            "sip_activated": int(acted * 0.7),
            "avg_churn_probability": round(random.uniform(0.05, 0.35), 3),
        })

write_table(pl.DataFrame(pers_rows), f"{GOLD}.agg_personalization")
print(f"Personalization aggs: {len(pers_rows)}")

# COMMAND ----------

# agg_kyc_funnel
kyc_funnel_rows = []
for channel in ["App", "Web", "Assisted"]:
    total = random.randint(10000, 30000)
    docs = int(total * random.uniform(0.85, 0.95))
    ckyc = int(docs * random.uniform(0.80, 0.92))
    video = int(ckyc * random.uniform(0.75, 0.90))
    verified = int(video * random.uniform(0.85, 0.95))
    failed = total - verified

    kyc_funnel_rows.append({
        "period_start": "2026-01-01",
        "period_end": "2026-03-14",
        "kyc_channel": channel,
        "total_applications": total,
        "docs_uploaded": docs,
        "ckyc_checked": ckyc,
        "video_kyc_done": video,
        "verified": verified,
        "failed": failed,
        "median_processing_mins": round(random.uniform(8, 45), 1),
        "p95_processing_mins": round(random.uniform(30, 120), 1),
        "top_failure_reason": random.choice(failure_reasons),
    })

write_table(pl.DataFrame(kyc_funnel_rows), f"{GOLD}.agg_kyc_funnel")
print(f"KYC funnel rows: {len(kyc_funnel_rows)}")

# COMMAND ----------

# fact_kyc_status
kyc_status_agg = defaultdict(lambda: {"last_type": None, "last_ts": None, "total": 0, "failures": 0, "total_time": 0})
for ke in kyc_events:
    cid = ke["customer_id"]
    kyc_status_agg[cid]["total"] += 1
    kyc_status_agg[cid]["last_type"] = ke["event_type"]
    kyc_status_agg[cid]["last_ts"] = ke["event_ts"]
    kyc_status_agg[cid]["total_time"] += ke["processing_time_mins"]
    if ke["verification_status"] == "Failed":
        kyc_status_agg[cid]["failures"] += 1

kyc_status_rows = []
for cust in customers:
    cid = cust["customer_id"]
    info = kyc_status_agg.get(cid, {"last_type": "Unknown", "last_ts": cust["onboarding_date"], "total": 0, "failures": 0, "total_time": 0})
    kyc_status_rows.append({
        "customer_id": cid,
        "kyc_status": cust["kyc_status"],
        "last_kyc_event_type": info["last_type"],
        "last_event_ts": info["last_ts"],
        "total_kyc_events": info["total"],
        "failure_count": info["failures"],
        "avg_processing_time_mins": round(info["total_time"] / max(info["total"], 1), 1),
    })

write_table(pl.DataFrame(kyc_status_rows), f"{GOLD}.fact_kyc_status")
print(f"KYC status: {len(kyc_status_rows)}")

# COMMAND ----------

# ML tables: churn scores and NBA
churn_rows = []
nba_rows = []
actions = ["SIP_Topup", "Rebalance", "Tax_Harvest", "New_Fund", "Goal_Review", "STP_Initiate"]

for cust in customers:
    churn_prob = round(random.betavariate(2, 8), 4)
    if not cust["is_active"]:
        churn_prob = round(random.betavariate(5, 3), 4)

    band = "HIGH" if churn_prob > 0.5 else ("MEDIUM" if churn_prob > 0.2 else "LOW")

    churn_rows.append({
        "customer_id": cust["customer_id"],
        "score_date": "2026-03-14",
        "churn_probability": churn_prob,
        "churn_risk_band": band,
        "top_risk_factor": random.choice(["Low_engagement", "No_recent_txn", "Negative_returns", "Goal_gap", "Competitor_switch"]),
        "days_since_last_txn": random.randint(0, 365),
        "sip_adherence_rate": round(random.uniform(0.5, 1.0), 2),
    })

    action = random.choice(actions)
    nba_rows.append({
        "customer_id": cust["customer_id"],
        "score_date": "2026-03-14",
        "recommended_action": action,
        "confidence": round(random.uniform(0.5, 0.98), 3),
        "action_detail": f"Recommended {action.replace('_',' ').lower()} based on portfolio analysis",
        "expected_impact_inr": round(random.uniform(5000, 500000), 0),
    })

write_table(pl.DataFrame(churn_rows), f"{ML}.churn_scores")
write_table(pl.DataFrame(nba_rows), f"{ML}.next_best_action")
print(f"Churn scores: {len(churn_rows)}, NBA: {len(nba_rows)}")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Summary
# MAGIC All synthetic data generated and loaded into Bronze, Silver, Gold, and ML layers.

# COMMAND ----------

print("=" * 60)
print("SAVERA DATA GENERATION COMPLETE")
print("=" * 60)
tables = [
    (BRONZE, "raw_instruments"), (BRONZE, "raw_nav_history"), (BRONZE, "raw_sector_mappings"),
    (BRONZE, "raw_customers"), (BRONZE, "raw_goals"), (BRONZE, "raw_kyc_events"),
    (BRONZE, "raw_kyc_documents_meta"), (BRONZE, "raw_transactions"), (BRONZE, "raw_holdings"),
    (BRONZE, "raw_app_events"), (BRONZE, "raw_alerts"), (BRONZE, "raw_risk_limits"),
    (GOLD, "dim_customer"), (GOLD, "dim_instrument"), (GOLD, "fact_transactions"),
    (GOLD, "fact_holdings_snapshot"), (GOLD, "fact_kyc_status"), (GOLD, "agg_aum_daily"),
    (GOLD, "agg_risk_metrics"), (GOLD, "agg_personalization"), (GOLD, "agg_aml_alerts"),
    (GOLD, "agg_kyc_funnel"),
    (ML, "churn_scores"), (ML, "next_best_action"),
]
for schema, table in tables:
    try:
        count = spark.table(f"{schema}.{table}").count()
        print(f"  {schema}.{table}: {count:,} rows")
    except Exception as e:
        print(f"  {schema}.{table}: ERROR - {e}")
