# BMS (BookMyShow) Data Architecture Modernization Demo

## Why This Demo Was Created

BookMyShow (BMS) is India's largest entertainment ticketing platform, processing millions of events daily across movies, live events, sports, and plays. Their data engineering team, led by Nishant Rathod, reached out to Databricks for help modernizing their data architecture.

**This demo was built to showcase a practical, end-to-end Medallion Architecture solution** that addresses BMS's specific pain points — and can be reused for any customer facing similar challenges with large-scale behavioral analytics, materialized view performance, and data governance.

---

## Business Context

### Current State (Problems)

| Problem | Impact |
|---------|--------|
| **30+ materialized views doing full refresh** | High compute costs; slow refresh cycles |
| **Column-level masking blocks incremental refresh** | Even when masked columns aren't used in the MV, the entire source table is ineligible |
| **Data retained since 2012-2013** | Growing data volumes make every query slower and more expensive |
| **"select *" mirroring from sources** | No optimized downstream data model; raw copies from MariaDB, MongoDB, MySQL, BigQuery/GA |
| **Large behavioral/analytics tables** | Aggregations are slow; distinct user counts across dimensions are incorrect (sum-of-distincts) |
| **No sessionization** | Cannot do funnel analysis or user journey reporting |

### Data Sources

| Source System | Data Type | Ingestion Path |
|---------------|-----------|----------------|
| MariaDB | User master data | Direct CDC → Databricks |
| MongoDB | User profiles, preferences | Direct CDC → Databricks |
| MySQL | Booking transactions | Direct CDC → Databricks |
| Google Analytics (BigQuery) | Web behavioral events | GA → BigQuery → S3 → Databricks |

---

## Solution Architecture

### Medallion Architecture (Bronze → Silver → Gold)

```
Source Systems          Bronze (Raw)              Silver (Clean)            Gold (Business)
┌──────────────┐   ┌─────────────────┐     ┌──────────────────┐     ┌────────────────────┐
│ MariaDB      │──▶│ user_raw        │────▶│ user_dim         │────▶│ marketing_         │
│ MongoDB      │   │ (PII + masks)   │     │ (no PII)         │     │ attribution        │
├──────────────┤   ├─────────────────┤     ├──────────────────┤     ├────────────────────┤
│ GA/BigQuery  │──▶│ web_events_raw  │────▶│ web_events_clean │────▶│ daily_event_       │
│ (via S3)     │   │ (PII + masks)   │     │ (no PII)         │     │ user_metrics       │
├──────────────┤   ├─────────────────┤     ├──────────────────┤     ├────────────────────┤
│ MySQL        │──▶│ txn_raw         │────▶│ transactions_    │     │ daily_unique_users │
│              │   │ (PII + masks)   │     │ clean            │     │ management_summary │
└──────────────┘   └─────────────────┘     ├──────────────────┤     │ user_sketches (HLL)│
                                           │ sessions         │     └────────────────────┘
                                           │ (sessionized)    │
                                           └──────────────────┘
```

### Key Design Decisions

1. **Bronze:** Append-only, schema close to source, technical columns added (`ingest_timestamp`, `source_system`). Column masks applied here for PII governance.

2. **Silver:** PII excluded (not just masked — removed entirely). This is the critical enabler for incremental MV refresh. Liquid Clustering replaces partitioning. Sessionization applied.

3. **Gold:** Pre-aggregated business metrics at stable grains. HLL sketches for flexible ad-hoc distinct counting. Star-like schema for BI tools.

---

## Demo Notebooks

Run in order:

| # | Notebook | What It Does | Duration |
|---|----------|-------------|----------|
| 00 | `00_config.py` | Creates catalog, schemas, sets parameters | ~30s |
| 01 | `01_data_generation.py` | Generates 50K users, 2M web events, 500K transactions | ~3-5 min |
| 02 | `02_bronze_layer.py` | Applies Liquid Clustering, column masks, shows masking problem | ~2-3 min |
| 03 | `03_silver_layer.py` | Cleans, deduplicates, sessionizes, excludes PII | ~3-5 min |
| 04 | `04_gold_layer.py` | Builds aggregates, HLL sketches, marketing attribution | ~3-5 min |
| 05 | `05_masking_incremental_refresh.py` | Demonstrates Pattern A & B, incremental vs full refresh | ~3-5 min |

**Total demo time:** ~15-25 minutes end-to-end

---

## Pros & Benefits

### For BMS Specifically

| Benefit | Details |
|---------|---------|
| **Cost reduction** | Incremental MV refresh processes only new/changed data instead of billions of rows. Estimated 70-90% cost reduction on MV refresh workloads. |
| **Faster refresh cycles** | Full refresh of 30+ MVs on 10+ years of data takes hours. Incremental refresh takes minutes. |
| **Correct distinct user counts** | Pre-aggregated Gold tables eliminate the "sum-of-distincts" error that plagues ad-hoc queries. |
| **Flexible analytics** | HLL sketches allow grouping by any combination of dimensions without pre-computing every permutation. |
| **Governance preserved** | PII stays masked in Bronze; analytics layers never see it. Stronger security posture. |
| **Sessionized behavior** | Enables funnel analysis, user journey mapping, and conversion attribution for the first time. |
| **Liquid Clustering** | Replaces rigid partitioning (which caused over-partitioning by event_name) with flexible, auto-managed optimization. |

### For Any Customer with Similar Challenges

- **Scalable pattern:** Works for any organization with large behavioral datasets
- **Source-system agnostic:** Same pattern applies whether data comes from GA, Segment, Snowplow, or custom pipelines
- **Incrementally adoptable:** Can be implemented table-by-table, not all-at-once

---

## Customer Q&A Reference

### Q: Can Databricks use both partitioning and clustering on the same table?

**No.** Liquid Clustering (`CLUSTER BY`) and physical partitioning (`PARTITIONED BY`) are mutually exclusive. We recommend **Liquid Clustering** as it:
- Handles multiple cluster keys without rigid folder hierarchies
- Eliminates the small-file problem from over-partitioning (e.g., partitioning by `event_name`)
- Supports partition evolution — change clustering keys without full table rewrite
- Replaces both partitioning and Z-ordering with a single strategy

**Recommendation for BMS:** Replace `PARTITIONED BY (event_date, event_name)` with `CLUSTER BY (event_date, event_name, user_id)`.

### Q: Why not use MERGE for append-only data?

For strictly append-only pipelines, simple `INSERT INTO` is sufficient and more efficient. However, we recommend supporting MERGE patterns for **operational resilience**: handling late-arriving data, corrections, and backfills. Start with append-only and introduce MERGE only when late/corrected data appears.

### Q: Does the Silver layer just reduce columns/rows, or does it actually aggregate?

**Both, intentionally:**
- **Silver:** Column/row reduction (subsetting). Fewer columns (drop PII/noise), fewer rows (dedup, filter invalid). Still granular (event-level).
- **Gold:** True aggregations. Pre-computed metrics (counts, sums, averages, conversion rates) that replace heavy GROUP BYs.

The pipeline: `Bronze (all data) → Silver (curated facts) → Gold (aggregated metrics)`.

### Q: What if we have 20+ dimensions and need GROUP BY on any combination?

Creating a pre-aggregated Gold table for every possible GROUP BY is impractical. The solution is **HLL (HyperLogLog) Sketches**:
- Store composable sketches grouped by the top 5-10 common dimensions
- Users can slice by any combination and merge sketches for correct distinct counts
- ~99% accuracy with 10-100x faster performance

**Caveat:** HLL is great for product analytics and dashboards. For financial analysis requiring 100% accuracy, use exact `COUNT(DISTINCT)` from Silver.

### Q: How do we keep the analytics/Silver tables in sync with Bronze?

Three options (from simplest to most robust):

1. **INSERT INTO** (daily job): Best for pure append-only sources
2. **MERGE INTO** (daily/hourly job): Handles late arrivals and corrections
3. **Lakeflow/DLT Streaming Pipeline**: Continuous streaming sync — new Bronze rows automatically flow to Silver. Recommended for production.

### Q: Why can't we use incremental refresh on MVs with column masks?

This is a Databricks platform limitation: if a source table has **any** column mask or row filter defined, **all** materialized views built on that table are restricted to full refresh — even if the MV query doesn't reference the masked columns.

**Workaround:** Create intermediate tables (Silver or analytics-only) that exclude masked columns. MVs built on these intermediate tables can use incremental refresh.

### Q: What about row tracking? Is it needed?

Yes. `delta.enableRowTracking = true` must be set on source tables for incremental MV refresh to work. It adds a small storage overhead but enables Databricks to identify which rows are new/changed without scanning the entire table.

### Q: How does this compare to just using serverless warehouses for full refresh?

Serverless warehouses help with elasticity (no cluster management) but don't solve the fundamental problem: **full refresh re-processes all data**. With 10+ years of data, even a fast serverless warehouse spends significant compute on data that hasn't changed. Incremental refresh is the real solution.

### Q: What about backfills? Won't we need to re-process historical data sometimes?

Yes, occasional backfills are expected (schema changes, bug fixes, new derived columns). The Medallion architecture handles this cleanly:
- Backfill only the affected date range in Silver
- Gold tables auto-refresh via incremental MVs
- Use `OPTIMIZE` after large backfills to compact files

### Q: Can we use Materialized Views for the Silver layer itself?

Technically yes, but not recommended when the source (Bronze) has column masks. MVs on masked sources can only do full refresh. Instead, use:
- **Delta tables + INSERT/MERGE jobs** for batch sync
- **DLT streaming tables** for continuous sync

The key insight: Silver should be regular Delta tables (not MVs), and Gold can use MVs on top of those unmasked Silver tables.

---

## Architecture Patterns Summary

### Pattern A: Secure Bronze, Unmasked Silver (Recommended)

```
Bronze (masked PII)  →  Silver (no PII, no masks)  →  Gold MVs (incremental refresh)
```

- Default recommendation
- PII never reaches analytics layers
- Simple governance model

### Pattern B: Analytics-Only Derived Tables

```
Bronze (masked PII)  →  silver_analytics.* (no masks)  →  Gold MVs (incremental refresh)
                    ↘  silver.* (standard transforms)
```

- For when existing masking policies can't be modified
- Parallel set of tables in a dedicated analytics schema
- Slightly more storage and ETL overhead

---

## Cleanup

To remove all demo objects:

```sql
DROP CATALOG IF EXISTS bms_demo CASCADE;
```

---

## References

- [Databricks Materialized Views](https://docs.databricks.com/en/sql/language-manual/sql-ref-materialized-views.html)
- [Liquid Clustering](https://docs.databricks.com/en/delta/clustering.html)
- [Column Masking](https://docs.databricks.com/en/data-governance/unity-catalog/column-masking.html)
- [HyperLogLog Functions](https://docs.databricks.com/en/sql/language-manual/functions/hll_sketch_agg.html)
- [Delta Live Tables / Lakeflow](https://docs.databricks.com/en/delta-live-tables/index.html)
- [Row Tracking](https://docs.databricks.com/en/delta/row-tracking.html)
