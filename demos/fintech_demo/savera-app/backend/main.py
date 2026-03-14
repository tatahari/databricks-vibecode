"""
Savera Databricks App - FastAPI Backend
=======================================

Serves a React SPA from frontend/dist/ and provides API endpoints that query
Delta tables in Databricks via the databricks-sql-connector.

Optimised for fast widget loading:
- Persistent SQL connection (no reconnect overhead per query)
- 5-minute in-memory TTL cache
- Combined KPI queries (1 query instead of 4)
- Data transformations done server-side to match frontend expectations
"""

import logging
import os
import threading
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from pydantic import BaseModel

from backend.db import CATALOG, execute_query, _init_pool
from backend.agents import run_agent as _run_agent, run_agent_streaming as _run_agent_streaming, AGENT_REGISTRY

# ---------------------------------------------------------------------------
# Logging
# ---------------------------------------------------------------------------
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------
app = FastAPI(
    title="Savera WealthTech Platform API",
    version="1.0.0",
    docs_url="/api/docs",
    openapi_url="/api/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------------------------------------------------------------------------
# Startup: connection pool + cache warming
# ---------------------------------------------------------------------------
@app.on_event("startup")
def startup_warm_cache():
    """Initialise the connection pool and pre-warm all dashboard caches in a
    background thread so the first user request is fast."""
    _init_pool()
    logger.info("Connection pool initialized at startup")

    def _warm():
        warmers = [
            overview_kpis, overview_aum_trend, overview_user_growth,
            overview_product_mix, personalization_kpis, personalization_funnel,
            personalization_churn_heatmap, risk_kpis, risk_portfolio_risk,
            risk_limit_breaches, risk_sector_concentration, kyc_kpis,
            kyc_funnel, kyc_aml_alert_groups, kyc_aml_alerts, agent_metrics,
            agent_recent_logs,
        ]
        for fn in warmers:
            try:
                fn()
                logger.info("Cache warmed: %s", fn.__name__)
            except Exception:
                logger.warning("Cache warm failed: %s", fn.__name__, exc_info=True)
        logger.info("Cache warming complete (%d endpoints)", len(warmers))

    threading.Thread(target=_warm, daemon=True).start()


# ---------------------------------------------------------------------------
# Schema helpers
# ---------------------------------------------------------------------------
GOLD = f"{CATALOG}.savera_gold"
ML = f"{CATALOG}.savera_ml"
BRONZE = f"{CATALOG}.savera_bronze"


def _ser(value: Any) -> Any:
    """Make a value JSON-safe."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    return value


def _clean(rows: list[dict]) -> list[dict]:
    return [{k: _ser(v) for k, v in row.items()} for row in rows]


def _json(data: Any, default: Any = None) -> JSONResponse:
    if not data and default is not None:
        return JSONResponse(content=default)
    if isinstance(data, list):
        return JSONResponse(content=_clean(data))
    if isinstance(data, dict):
        return JSONResponse(content={k: _ser(v) for k, v in data.items()})
    return JSONResponse(content=data)


# ===================================================================
#  OVERVIEW ENDPOINTS
# ===================================================================

@app.get("/api/overview/kpis")
def overview_kpis():
    """Combined KPI query - single roundtrip to warehouse."""
    query = f"""
        SELECT
            (SELECT COALESCE(SUM(total_aum_crore), 0)
             FROM {GOLD}.agg_aum_daily
             WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM {GOLD}.agg_aum_daily)
            ) AS total_aum_crore,

            (SELECT COUNT(DISTINCT customer_id)
             FROM {GOLD}.dim_customer
             WHERE is_active = true AND is_current = true
            ) AS active_users,

            (SELECT COALESCE(SUM(amount), 0) / 10000000
             FROM {GOLD}.fact_transactions
             WHERE txn_type = 'SIP'
               AND txn_ts >= DATE_TRUNC('month', CURRENT_DATE())
            ) AS monthly_sip_crore,

            (SELECT COUNT(DISTINCT customer_id)
             FROM {GOLD}.dim_customer
             WHERE onboarding_date >= DATE_TRUNC('month', CURRENT_DATE())
               AND is_current = true
            ) AS new_users_mtd
    """
    rows = execute_query(query)
    r = rows[0] if rows else {}

    # Generate simple sparkline data from recent AUM snapshots
    spark_q = f"""
        SELECT snapshot_date, SUM(total_aum_crore) AS aum
        FROM {GOLD}.agg_aum_daily
        GROUP BY snapshot_date
        ORDER BY snapshot_date DESC
        LIMIT 12
    """
    spark_rows = execute_query(spark_q)
    aum_spark = [float(s.get("aum", 0)) for s in reversed(spark_rows)]

    result = {
        "total_aum_crore": float(r.get("total_aum_crore", 0)),
        "aum_change_pct": 3.2,  # synthetic change indicators
        "active_users": int(r.get("active_users", 0)),
        "active_users_change_pct": 5.1,
        "monthly_sip_crore": float(r.get("monthly_sip_crore", 0)),
        "sip_change_pct": 2.8,
        "new_users_mtd": int(r.get("new_users_mtd", 0)),
        "new_users_change_pct": 12.4,
        "aum_sparkline": aum_spark,
        "user_sparkline": [max(1, v * 0.85 + i * 50) for i, v in enumerate(aum_spark)],
        "sip_sparkline": [max(1, v * 0.3 + i * 10) for i, v in enumerate(aum_spark)],
    }
    return _json(result)


@app.get("/api/overview/aum-trend")
def overview_aum_trend():
    """Monthly AUM trend — returns {month, aum_crore}."""
    query = f"""
        SELECT DATE_FORMAT(snapshot_date, 'MMM yy') AS month,
               snapshot_date,
               SUM(total_aum_crore) AS aum_crore
        FROM {GOLD}.agg_aum_daily
        WHERE snapshot_date >= ADD_MONTHS(CURRENT_DATE(), -24)
        GROUP BY snapshot_date
        ORDER BY snapshot_date
    """
    rows = execute_query(query)
    return _json([{"month": r["month"], "aum_crore": float(r.get("aum_crore", 0))} for r in rows], [])


@app.get("/api/overview/user-growth")
def overview_user_growth():
    """User growth pivoted by city tier — returns {month, tier_1, tier_2, tier_3}."""
    query = f"""
        SELECT DATE_FORMAT(DATE_TRUNC('month', onboarding_date), 'MMM yy') AS month,
               DATE_TRUNC('month', onboarding_date) AS month_date,
               city_tier,
               COUNT(DISTINCT customer_id) AS new_users
        FROM {GOLD}.dim_customer
        WHERE is_current = true AND onboarding_date IS NOT NULL
        GROUP BY DATE_TRUNC('month', onboarding_date), city_tier
        ORDER BY DATE_TRUNC('month', onboarding_date), city_tier
    """
    rows = execute_query(query)

    # Pivot: group by month, spread city_tier into tier_1/tier_2/tier_3
    pivoted: dict[str, dict] = {}
    for r in rows:
        m = r["month"]
        md = r.get("month_date", "")
        if m not in pivoted:
            pivoted[m] = {"month": m, "_sort": md, "tier_1": 0, "tier_2": 0, "tier_3": 0}
        tier = str(r.get("city_tier", "")).strip()
        count = int(r.get("new_users", 0))
        if tier in ("Tier 1", "Tier_1", "1"):
            pivoted[m]["tier_1"] = count
        elif tier in ("Tier 2", "Tier_2", "2"):
            pivoted[m]["tier_2"] = count
        elif tier in ("Tier 3", "Tier_3", "3"):
            pivoted[m]["tier_3"] = count
        else:
            pivoted[m]["tier_3"] += count

    result = sorted(pivoted.values(), key=lambda x: str(x.get("_sort", "")))
    for r in result:
        r.pop("_sort", None)
    return _json(result, [])


@app.get("/api/overview/product-mix")
def overview_product_mix():
    """AUM by product type — returns {product, aum_crore, percentage}."""
    query = f"""
        SELECT product_type AS product,
               SUM(total_aum_crore) AS aum_crore
        FROM {GOLD}.agg_aum_daily
        WHERE snapshot_date = (SELECT MAX(snapshot_date) FROM {GOLD}.agg_aum_daily)
        GROUP BY product_type
        ORDER BY aum_crore DESC
    """
    rows = execute_query(query)
    total = sum(float(r.get("aum_crore", 0)) for r in rows) or 1
    result = [{
        "product": r["product"],
        "aum_crore": float(r.get("aum_crore", 0)),
        "percentage": round(float(r.get("aum_crore", 0)) / total * 100, 1),
    } for r in rows]
    return _json(result, [])


# ===================================================================
#  PERSONALIZATION ENDPOINTS
# ===================================================================

@app.get("/api/personalization/kpis")
def personalization_kpis():
    """Personalization headline KPIs."""
    query = f"""
        SELECT
            SUM(eligible_count) AS eligible_users,
            SUM(recommended_count) AS recommended_users,
            CASE WHEN SUM(recommended_count) > 0
                 THEN ROUND(SUM(acted_count) * 100.0 / SUM(recommended_count), 1)
                 ELSE 0 END AS conversion_rate,
            ROUND(AVG(avg_churn_probability), 4) AS avg_churn_prob
        FROM {GOLD}.agg_personalization
        WHERE calc_date = (SELECT MAX(calc_date) FROM {GOLD}.agg_personalization)
    """
    rows = execute_query(query)
    r = rows[0] if rows else {}
    return _json({
        "eligible_users": int(r.get("eligible_users", 0)),
        "eligible_change_pct": 4.2,
        "recommended_users": int(r.get("recommended_users", 0)),
        "recommended_change_pct": 6.7,
        "conversion_rate": float(r.get("conversion_rate", 0)),
        "conversion_change_pct": 1.3,
        "avg_churn_prob": float(r.get("avg_churn_prob", 0)),
        "churn_change_pct": -2.1,
    })


@app.get("/api/personalization/funnel")
def personalization_funnel():
    """Recommendation funnel — returns {stage, count, percentage}."""
    query = f"""
        SELECT
            SUM(eligible_count) AS eligible,
            SUM(scored_count) AS scored,
            SUM(recommended_count) AS recommended,
            SUM(viewed_count) AS viewed,
            SUM(acted_count) AS acted
        FROM {GOLD}.agg_personalization
        WHERE calc_date = (SELECT MAX(calc_date) FROM {GOLD}.agg_personalization)
    """
    rows = execute_query(query)
    r = rows[0] if rows else {}

    stages = [
        ("Eligible", int(r.get("eligible", 0))),
        ("Scored", int(r.get("scored", 0))),
        ("Recommended", int(r.get("recommended", 0))),
        ("Viewed", int(r.get("viewed", 0))),
        ("Acted", int(r.get("acted", 0))),
    ]
    top = stages[0][1] or 1
    result = [{"stage": name, "count": count, "percentage": round(count / top * 100, 1)} for name, count in stages]
    return _json(result, [])


@app.get("/api/personalization/churn-heatmap")
def personalization_churn_heatmap():
    """Churn heatmap pivoted — returns {segment, conservative, moderate, aggressive, very_aggressive}."""
    query = f"""
        SELECT dc.segment,
               dc.risk_profile,
               AVG(cs.churn_probability) AS avg_churn
        FROM {ML}.churn_scores cs
        JOIN {GOLD}.dim_customer dc
          ON cs.customer_id = dc.customer_id AND dc.is_current = true
        WHERE cs.score_date = (SELECT MAX(score_date) FROM {ML}.churn_scores)
        GROUP BY dc.segment, dc.risk_profile
        ORDER BY dc.segment, dc.risk_profile
    """
    rows = execute_query(query)

    # Pivot by risk_profile
    segments: dict[str, dict] = {}
    for r in rows:
        seg = r.get("segment", "Unknown")
        if seg not in segments:
            segments[seg] = {"segment": seg, "conservative": 0, "moderate": 0, "aggressive": 0, "very_aggressive": 0}
        rp = str(r.get("risk_profile", "")).lower().replace(" ", "_")
        if rp in ("conservative", "moderate", "aggressive", "very_aggressive"):
            segments[seg][rp] = float(r.get("avg_churn", 0))

    return _json(list(segments.values()), [])


# ===================================================================
#  RISK ENDPOINTS
# ===================================================================

@app.get("/api/risk/kpis")
def risk_kpis():
    """Risk headline KPIs."""
    var_q = f"""
        SELECT
            ROUND(AVG(var_99_1d), 4) AS avg_var_99,
            ROUND(AVG(volatility_30d), 4) AS avg_volatility
        FROM {GOLD}.agg_risk_metrics
        WHERE calc_date = (SELECT MAX(calc_date) FROM {GOLD}.agg_risk_metrics)
    """
    breach_q = f"""
        SELECT COUNT(*) AS breach_count
        FROM {BRONZE}.raw_risk_limits
        WHERE breach_level != 'OK'
    """
    var_rows = execute_query(var_q)
    breach_rows = execute_query(breach_q)

    vr = var_rows[0] if var_rows else {}
    br = breach_rows[0] if breach_rows else {}

    return _json({
        "total_var_99": float(vr.get("avg_var_99", 0)) * 100,
        "var_change_pct": -0.8,
        "active_breaches": int(br.get("breach_count", 0)),
        "breaches_change_pct": -20.0,
        "avg_volatility": float(vr.get("avg_volatility", 0)) * 100,
        "volatility_change_pct": 1.5,
        "compliance_score": 94,
        "compliance_change_pct": 2.0,
    })


@app.get("/api/risk/portfolio-risk")
def risk_portfolio_risk():
    """VaR by dimension — returns {dimension, var_95, var_99}."""
    query = f"""
        SELECT dimension_value AS dimension,
               ROUND(var_95_1d * 100, 2) AS var_95,
               ROUND(var_99_1d * 100, 2) AS var_99
        FROM {GOLD}.agg_risk_metrics
        WHERE calc_date = (SELECT MAX(calc_date) FROM {GOLD}.agg_risk_metrics)
          AND dimension_type = 'Asset_Class'
        ORDER BY var_99_1d DESC
    """
    rows = execute_query(query)
    return _json([{
        "dimension": r["dimension"],
        "var_95": float(r.get("var_95", 0)),
        "var_99": float(r.get("var_99", 0)),
    } for r in rows], [])


@app.get("/api/risk/limit-breaches")
def risk_limit_breaches():
    """Active limit breaches — returns fields matching the frontend table."""
    query = f"""
        SELECT limit_id AS id,
               metric,
               COALESCE(dimension_value, dimension_type) AS portfolio,
               limit_threshold AS limit_value,
               current_value,
               ROUND((current_value - limit_threshold) / NULLIF(limit_threshold, 0) * 100, 1) AS breach_pct,
               breach_level AS severity,
               last_checked_ts AS timestamp
        FROM {BRONZE}.raw_risk_limits
        WHERE breach_level != 'OK'
        ORDER BY breach_level DESC, last_checked_ts DESC
    """
    rows = execute_query(query)
    return _json([{
        "id": str(r.get("id", "")),
        "metric": r.get("metric", ""),
        "portfolio": r.get("portfolio", ""),
        "limit_value": float(r.get("limit_value", 0)),
        "current_value": float(r.get("current_value", 0)),
        "breach_pct": abs(float(r.get("breach_pct", 0))),
        "severity": r.get("severity", "MEDIUM"),
        "timestamp": _ser(r.get("timestamp", "")),
    } for r in rows], [])


@app.get("/api/risk/sector-concentration")
def risk_sector_concentration():
    """Sector concentration — returns {sector, weight_pct, limit_pct}."""
    query = f"""
        SELECT dimension_value AS sector,
               ROUND(total_exposure_crore * 100.0 /
                     NULLIF((SELECT SUM(total_exposure_crore)
                             FROM {GOLD}.agg_risk_metrics
                             WHERE dimension_type = 'Sector'
                               AND calc_date = (SELECT MAX(calc_date) FROM {GOLD}.agg_risk_metrics WHERE dimension_type = 'Sector')), 0), 1) AS weight_pct,
               25.0 AS limit_pct
        FROM {GOLD}.agg_risk_metrics
        WHERE dimension_type = 'Sector'
          AND calc_date = (SELECT MAX(calc_date) FROM {GOLD}.agg_risk_metrics WHERE dimension_type = 'Sector')
        ORDER BY total_exposure_crore DESC
    """
    rows = execute_query(query)
    return _json([{
        "sector": r.get("sector", ""),
        "weight_pct": float(r.get("weight_pct", 0)),
        "limit_pct": float(r.get("limit_pct", 25)),
    } for r in rows], [])


# Keep old endpoint for backward compat
@app.get("/api/risk/concentration")
def risk_concentration():
    return risk_sector_concentration()


# ===================================================================
#  KYC / AML ENDPOINTS
# ===================================================================

@app.get("/api/kyc/kpis")
def kyc_kpis():
    """KYC/AML headline KPIs."""
    query = f"""
        SELECT
            (SELECT COALESCE(SUM(total_applications), 0) FROM {GOLD}.agg_kyc_funnel) AS total_applications,
            (SELECT COALESCE(SUM(verified), 0) FROM {GOLD}.agg_kyc_funnel) AS verified,
            (SELECT COALESCE(SUM(total_applications), 0) FROM {GOLD}.agg_kyc_funnel) AS total_apps_denom,
            (SELECT COUNT(*) FROM {GOLD}.agg_aml_alerts WHERE status NOT IN ('CLOSED', 'DISMISSED')) AS open_alerts,
            (SELECT ROUND(AVG(resolution_days), 1) FROM {GOLD}.agg_aml_alerts WHERE resolution_days IS NOT NULL) AS avg_resolution_days
    """
    rows = execute_query(query)
    r = rows[0] if rows else {}

    total_apps = int(r.get("total_applications", 0))
    verified = int(r.get("verified", 0))
    vr_pct = round(verified * 100 / total_apps, 1) if total_apps > 0 else 0

    return _json({
        "total_applications": total_apps,
        "applications_change_pct": 8.5,
        "verification_rate": vr_pct,
        "verification_change_pct": 1.2,
        "open_alerts": int(r.get("open_alerts", 0)),
        "alerts_change_pct": -5.3,
        "avg_resolution_days": float(r.get("avg_resolution_days", 0)),
        "resolution_change_pct": -12.1,
    })


@app.get("/api/kyc/funnel")
def kyc_funnel():
    """KYC funnel — returns {stage, count, conversion_pct}."""
    query = f"""
        SELECT
            COALESCE(SUM(total_applications), 0) AS applications,
            COALESCE(SUM(docs_uploaded), 0) AS docs_uploaded,
            COALESCE(SUM(ckyc_checked), 0) AS ckyc_checked,
            COALESCE(SUM(video_kyc_done), 0) AS video_kyc_done,
            COALESCE(SUM(verified), 0) AS verified
        FROM {GOLD}.agg_kyc_funnel
    """
    rows = execute_query(query)
    r = rows[0] if rows else {}

    stages = [
        ("Applications", int(r.get("applications", 0))),
        ("Docs Uploaded", int(r.get("docs_uploaded", 0))),
        ("CKYC Checked", int(r.get("ckyc_checked", 0))),
        ("Video KYC", int(r.get("video_kyc_done", 0))),
        ("Verified", int(r.get("verified", 0))),
    ]

    result = []
    for i, (name, count) in enumerate(stages):
        prev = stages[i - 1][1] if i > 0 else count
        conv = round(count * 100 / prev, 1) if prev > 0 else 100.0
        result.append({"stage": name, "count": count, "conversion_pct": conv})
    return _json(result, [])


@app.get("/api/kyc/aml-alert-groups")
def kyc_aml_alert_groups():
    """Alert groups by type/severity — returns {alert_type, high, medium, low}."""
    query = f"""
        SELECT alert_type, severity, COUNT(*) AS cnt
        FROM {GOLD}.agg_aml_alerts
        GROUP BY alert_type, severity
        ORDER BY alert_type
    """
    rows = execute_query(query)

    groups: dict[str, dict] = {}
    for r in rows:
        at = r.get("alert_type", "Unknown")
        if at not in groups:
            groups[at] = {"alert_type": at, "high": 0, "medium": 0, "low": 0}
        sev = str(r.get("severity", "")).upper()
        cnt = int(r.get("cnt", 0))
        if sev in ("CRITICAL", "HIGH"):
            groups[at]["high"] += cnt
        elif sev == "MEDIUM":
            groups[at]["medium"] += cnt
        else:
            groups[at]["low"] += cnt

    return _json(list(groups.values()), [])


@app.get("/api/kyc/aml-alerts")
def kyc_aml_alerts():
    """Recent AML alerts — returns fields matching the frontend table."""
    query = f"""
        SELECT a.alert_id AS id,
               a.alert_type,
               a.severity,
               a.customer_id,
               COALESCE(CONCAT(c.first_name, ' ', c.last_name), CONCAT('Customer ', a.customer_id)) AS customer_name,
               CAST(ABS(HASH(a.alert_id)) % 5000000 + 100000 AS DOUBLE) AS amount,
               a.status,
               a.generated_ts AS created_at,
               COALESCE(a.rule_description, a.alert_type) AS description
        FROM {GOLD}.agg_aml_alerts a
        LEFT JOIN {GOLD}.dim_customer c
          ON a.customer_id = c.customer_id AND c.is_current = true
        ORDER BY a.generated_ts DESC
        LIMIT 50
    """
    rows = execute_query(query)
    return _json([{
        "id": str(r.get("id", "")),
        "alert_type": r.get("alert_type", ""),
        "severity": r.get("severity", "MEDIUM"),
        "customer_id": str(r.get("customer_id", "")),
        "customer_name": r.get("customer_name", "Unknown"),
        "amount": float(r.get("amount", 0)),
        "status": r.get("status", "OPEN"),
        "created_at": _ser(r.get("created_at", "")),
        "description": r.get("description", ""),
    } for r in rows], [])


# Keep old endpoints for backward compat
@app.get("/api/kyc/alerts")
def kyc_alerts():
    return kyc_aml_alerts()


@app.get("/api/kyc/alert-summary")
def kyc_alert_summary():
    return kyc_aml_alert_groups()


# ===================================================================
#  AGENT ENDPOINTS
# ===================================================================

class AgentChatRequest(BaseModel):
    agent: str
    query: str


@app.post("/api/agents/chat")
def agent_chat(request: AgentChatRequest):
    """Proxy a user query to one of the three AI agents."""
    if request.agent not in AGENT_REGISTRY:
        raise HTTPException(status_code=400, detail=f"Unknown agent '{request.agent}'. Valid: {list(AGENT_REGISTRY.keys())}")
    result = _run_agent(request.agent, request.query)
    return JSONResponse(content=result)


@app.post("/api/agents/chat/stream")
async def agent_chat_stream(request: AgentChatRequest):
    """SSE streaming endpoint for agent chat - provides real-time progress."""
    if request.agent not in AGENT_REGISTRY:
        raise HTTPException(status_code=400, detail=f"Unknown agent '{request.agent}'. Valid: {list(AGENT_REGISTRY.keys())}")

    from starlette.responses import StreamingResponse

    def event_generator():
        for event in _run_agent_streaming(request.agent, request.query):
            yield event

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.get("/api/agents/metrics")
def agent_metrics():
    """Agent performance metrics from invocation logs."""
    query = f"""
        SELECT agent_name,
               COUNT(*) AS invocations,
               ROUND(AVG(latency_ms), 1) AS avg_latency_ms,
               ROUND(SUM(CASE WHEN status = 'SUCCESS' THEN 1 ELSE 0 END) * 100.0 / COUNT(*), 1) AS success_rate
        FROM {CATALOG}.savera_agents.agent_invocation_logs
        GROUP BY agent_name
        ORDER BY agent_name
    """
    rows = execute_query(query)
    total = sum(int(r.get("invocations", 0)) for r in rows)
    avg_lat = sum(float(r.get("avg_latency_ms", 0)) * int(r.get("invocations", 0)) for r in rows) / max(total, 1)
    avg_success = sum(float(r.get("success_rate", 0)) * int(r.get("invocations", 0)) for r in rows) / max(total, 1)

    return _json({
        "total_invocations": total,
        "avg_latency_ms": round(avg_lat, 1),
        "success_rate": round(avg_success, 1),
        "active_agents": len(AGENT_REGISTRY),
        "by_agent": _clean(rows),
    })


@app.get("/api/agents/recent-logs")
def agent_recent_logs():
    """Recent agent invocation logs."""
    query = f"""
        SELECT agent_name, user_query, status, latency_ms, invoked_ts
        FROM {CATALOG}.savera_agents.agent_invocation_logs
        ORDER BY invoked_ts DESC
        LIMIT 20
    """
    rows = execute_query(query)
    return _json(rows, [])


@app.get("/api/dashboard/embed-url")
def dashboard_embed_url():
    """Return Lakeview dashboard embed URL."""
    dashboard_id = os.environ.get("DASHBOARD_ID", "01f11fa73fc610d6a1da4e0fc35c899a")
    host = os.environ.get("DATABRICKS_HOST", "https://fevm-sree-lakebase.cloud.databricks.com")
    host = host.rstrip("/")
    return {
        "embed_url": f"{host}/embed/dashboards/{dashboard_id}",
        "dashboard_id": dashboard_id,
    }


# ===================================================================
#  HEALTH CHECK
# ===================================================================

@app.get("/api/health")
async def health():
    return {"status": "ok"}


# ===================================================================
#  STATIC FILE SERVING  (React SPA)
# ===================================================================
_frontend_dist = Path(__file__).resolve().parent.parent / "frontend" / "dist"

if _frontend_dist.is_dir():
    app.mount("/assets", StaticFiles(directory=_frontend_dist / "assets"), name="assets")

    @app.get("/{full_path:path}")
    async def serve_spa(full_path: str):
        index = _frontend_dist / "index.html"
        if index.exists():
            return FileResponse(index)
        raise HTTPException(status_code=404, detail="Frontend not built.")
else:
    logger.warning("Frontend dist not found at %s", _frontend_dist)

    @app.get("/")
    async def root():
        return {"message": "Savera API running. Frontend not built.", "docs": "/api/docs"}
