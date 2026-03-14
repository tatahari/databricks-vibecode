-- Savera Demo: Create all tables across Bronze, Silver, Gold, ML, Agents schemas
-- Execute against: sree_lakebase_catalog

-- ============================================================
-- BRONZE LAYER
-- ============================================================

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_bronze.raw_instruments (
  product_id STRING,
  scheme_name STRING,
  product_type STRING,
  category STRING,
  sub_category STRING,
  benchmark_index STRING,
  amc_name STRING,
  expense_ratio DOUBLE,
  riskometer STRING,
  launch_date DATE,
  aum_crore DOUBLE
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_bronze.raw_nav_history (
  product_id STRING,
  date DATE,
  nav DOUBLE,
  benchmark_nav DOUBLE,
  return_1d DOUBLE,
  return_30d DOUBLE,
  volatility_30d DOUBLE,
  volatility_90d DOUBLE,
  drawdown_from_peak DOUBLE
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_bronze.raw_sector_mappings (
  product_id STRING,
  sector STRING,
  weight DOUBLE,
  market_cap_bucket STRING
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_bronze.raw_customers (
  customer_id STRING,
  first_name STRING,
  last_name STRING,
  gender STRING,
  date_of_birth DATE,
  age INT,
  phone STRING,
  email STRING,
  city STRING,
  state STRING,
  pin_code STRING,
  city_tier INT,
  occupation STRING,
  income_band STRING,
  risk_profile STRING,
  risk_score INT,
  onboarding_date DATE,
  kyc_status STRING,
  segment STRING,
  is_active BOOLEAN,
  referral_source STRING
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_bronze.raw_goals (
  goal_id STRING,
  customer_id STRING,
  goal_type STRING,
  target_amount DOUBLE,
  current_value DOUBLE,
  start_date DATE,
  target_date DATE,
  monthly_sip DOUBLE,
  funding_mode STRING,
  goal_risk_profile STRING,
  status STRING
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_bronze.raw_kyc_events (
  kyc_id STRING,
  customer_id STRING,
  event_type STRING,
  event_ts TIMESTAMP,
  kyc_channel STRING,
  verification_status STRING,
  failure_reason STRING,
  reviewer_id STRING,
  processing_time_mins INT
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_bronze.raw_kyc_documents_meta (
  doc_id STRING,
  customer_id STRING,
  doc_type STRING,
  upload_ts TIMESTAMP,
  status STRING,
  masked_doc_number STRING,
  issuing_authority STRING,
  expiry_date DATE
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_bronze.raw_transactions (
  txn_id STRING,
  customer_id STRING,
  product_type STRING,
  product_id STRING,
  scheme_name STRING,
  txn_type STRING,
  txn_ts TIMESTAMP,
  amount DOUBLE,
  nav DOUBLE,
  units DOUBLE,
  channel STRING,
  broker_code STRING,
  source_of_funds STRING,
  source_of_funds_flag STRING
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_bronze.raw_holdings (
  snapshot_date DATE,
  customer_id STRING,
  product_type STRING,
  product_id STRING,
  units DOUBLE,
  avg_cost DOUBLE,
  market_value DOUBLE,
  unrealized_pnl DOUBLE,
  unrealized_pnl_pct DOUBLE,
  sector STRING,
  risk_score DOUBLE
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_bronze.raw_app_events (
  event_id STRING,
  customer_id STRING,
  event_ts TIMESTAMP,
  platform STRING,
  event_type STRING,
  page_name STRING,
  referrer STRING,
  campaign_id STRING,
  session_id STRING,
  time_on_page_sec INT,
  scroll_depth_pct INT
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_bronze.raw_alerts (
  alert_id STRING,
  customer_id STRING,
  alert_type STRING,
  generated_ts TIMESTAMP,
  severity STRING,
  rule_id STRING,
  rule_description STRING,
  status STRING,
  closure_ts TIMESTAMP,
  closure_reason STRING,
  reviewer_id STRING
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_bronze.raw_risk_limits (
  limit_id STRING,
  dimension_type STRING,
  dimension_value STRING,
  metric STRING,
  limit_threshold DOUBLE,
  warning_threshold DOUBLE,
  breach_level STRING,
  current_value DOUBLE,
  last_checked_ts TIMESTAMP
) USING DELTA;

-- ============================================================
-- GOLD LAYER (aggregation tables - will be populated by transforms)
-- ============================================================

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_gold.dim_customer (
  customer_id STRING,
  first_name STRING,
  last_name STRING,
  gender STRING,
  date_of_birth DATE,
  age INT,
  city STRING,
  state STRING,
  city_tier INT,
  occupation STRING,
  income_band STRING,
  risk_profile STRING,
  risk_score INT,
  onboarding_date DATE,
  kyc_status STRING,
  segment STRING,
  is_active BOOLEAN,
  referral_source STRING,
  effective_from TIMESTAMP,
  effective_to TIMESTAMP,
  is_current BOOLEAN
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_gold.dim_instrument (
  product_id STRING,
  scheme_name STRING,
  product_type STRING,
  category STRING,
  sub_category STRING,
  benchmark_index STRING,
  amc_name STRING,
  expense_ratio DOUBLE,
  riskometer STRING,
  launch_date DATE,
  aum_crore DOUBLE
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_gold.fact_transactions (
  txn_id STRING,
  customer_id STRING,
  product_type STRING,
  product_id STRING,
  scheme_name STRING,
  txn_type STRING,
  txn_ts TIMESTAMP,
  txn_date DATE,
  txn_month STRING,
  amount DOUBLE,
  nav DOUBLE,
  units DOUBLE,
  channel STRING,
  source_of_funds STRING,
  source_of_funds_flag STRING
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_gold.fact_holdings_snapshot (
  snapshot_date DATE,
  customer_id STRING,
  product_type STRING,
  product_id STRING,
  units DOUBLE,
  avg_cost DOUBLE,
  market_value DOUBLE,
  unrealized_pnl DOUBLE,
  unrealized_pnl_pct DOUBLE,
  sector STRING,
  risk_score DOUBLE
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_gold.fact_kyc_status (
  customer_id STRING,
  kyc_status STRING,
  last_kyc_event_type STRING,
  last_event_ts TIMESTAMP,
  total_kyc_events INT,
  failure_count INT,
  avg_processing_time_mins DOUBLE
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_gold.agg_aum_daily (
  snapshot_date DATE,
  city_tier INT,
  segment STRING,
  product_type STRING,
  risk_profile STRING,
  total_aum DOUBLE,
  total_aum_crore DOUBLE,
  customer_count BIGINT,
  avg_aum_per_customer DOUBLE
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_gold.agg_risk_metrics (
  calc_date DATE,
  dimension_type STRING,
  dimension_value STRING,
  var_95_1d DOUBLE,
  var_99_1d DOUBLE,
  volatility_30d DOUBLE,
  max_drawdown_1y DOUBLE,
  concentration_hhi DOUBLE,
  total_exposure_crore DOUBLE
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_gold.agg_personalization (
  calc_date DATE,
  segment STRING,
  risk_profile STRING,
  eligible_count BIGINT,
  scored_count BIGINT,
  recommended_count BIGINT,
  viewed_count BIGINT,
  acted_count BIGINT,
  sip_suggested BIGINT,
  sip_activated BIGINT,
  avg_churn_probability DOUBLE
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_gold.agg_aml_alerts (
  alert_id STRING,
  customer_id STRING,
  alert_type STRING,
  generated_ts TIMESTAMP,
  severity STRING,
  rule_id STRING,
  rule_description STRING,
  status STRING,
  closure_ts TIMESTAMP,
  closure_reason STRING,
  reviewer_id STRING,
  resolution_days DOUBLE
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_gold.agg_kyc_funnel (
  period_start DATE,
  period_end DATE,
  kyc_channel STRING,
  total_applications BIGINT,
  docs_uploaded BIGINT,
  ckyc_checked BIGINT,
  video_kyc_done BIGINT,
  verified BIGINT,
  failed BIGINT,
  median_processing_mins DOUBLE,
  p95_processing_mins DOUBLE,
  top_failure_reason STRING
) USING DELTA;

-- ============================================================
-- ML LAYER
-- ============================================================

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_ml.churn_scores (
  customer_id STRING,
  score_date DATE,
  churn_probability DOUBLE,
  churn_risk_band STRING,
  top_risk_factor STRING,
  days_since_last_txn INT,
  sip_adherence_rate DOUBLE
) USING DELTA;

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_ml.next_best_action (
  customer_id STRING,
  score_date DATE,
  recommended_action STRING,
  confidence DOUBLE,
  action_detail STRING,
  expected_impact_inr DOUBLE
) USING DELTA;

-- ============================================================
-- AGENTS LAYER
-- ============================================================

CREATE TABLE IF NOT EXISTS sree_lakebase_catalog.savera_agents.agent_invocation_logs (
  invocation_id STRING,
  agent_name STRING,
  invoked_ts TIMESTAMP,
  user_query STRING,
  agent_response STRING,
  tools_called STRING,
  latency_ms INT,
  token_count INT,
  status STRING
) USING DELTA;
