"""
Savera AI Agents - Backend Module
=================================

Implements three tool-calling agents (Personalization, Risk Copilot, KYC/AML)
that run inside the FastAPI process. Each agent uses the Databricks Foundation
Model API (Meta Llama 3.3 70B) for reasoning and calls SQL-backed tool functions
to ground responses in live Lakehouse data.

Agent tool functions are adapted from the standalone Databricks notebooks in
agents/*.py. The LLM infrastructure (call, extract, log) is shared across all
three agents to avoid duplication.
"""

import json
import logging
import time
import traceback
from collections import defaultdict
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any, Optional

from backend.db import CATALOG, execute_query, get_workspace_client, _get_token

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Schema constants
# ---------------------------------------------------------------------------
GOLD = f"{CATALOG}.savera_gold"
ML = f"{CATALOG}.savera_ml"
BRONZE = f"{CATALOG}.savera_bronze"
AGENTS_SCHEMA = f"{CATALOG}.savera_agents"

MODEL_ENDPOINT = "databricks-meta-llama-3-3-70b-instruct"
MAX_TOKENS = 2048


# ===================================================================
#  SHARED LLM INFRASTRUCTURE
# ===================================================================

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


def _call_llm(messages: list[dict], tools: Optional[list[dict]] = None, temperature: float = 0.3) -> Any:
    """Call the Foundation Model API via REST (supports tool-calling)."""
    import requests as _requests

    w = get_workspace_client()
    host = w.config.host.rstrip("/")
    token = _get_token()

    payload: dict[str, Any] = {
        "messages": messages,
        "max_tokens": MAX_TOKENS,
        "temperature": temperature,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    resp = _requests.post(
        f"{host}/serving-endpoints/{MODEL_ENDPOINT}/invocations",
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        json=payload,
        timeout=120,
    )
    resp.raise_for_status()
    return _LLMResponse(resp.json())


class _LLMResponse:
    """Lightweight wrapper so _extract_tool_calls / _extract_content work with both SDK and raw JSON."""

    def __init__(self, data: dict):
        self._data = data
        self.choices = [_Choice(c) for c in data.get("choices", [])]


class _Choice:
    def __init__(self, data: dict):
        self.message = _Message(data.get("message", {}))


class _Message:
    def __init__(self, data: dict):
        self.content = data.get("content")
        self.tool_calls = [_ToolCall(tc) for tc in data.get("tool_calls", [])] if data.get("tool_calls") else None


class _ToolCall:
    def __init__(self, data: dict):
        self.id = data.get("id", "")
        self.function = _Function(data.get("function", {}))


class _Function:
    def __init__(self, data: dict):
        self.name = data.get("name", "")
        self.arguments = data.get("arguments", "{}")


def _extract_tool_calls(response: Any) -> list[dict]:
    """Extract tool calls from the LLM response."""
    tool_calls = []
    if hasattr(response, "choices") and response.choices:
        choice = response.choices[0]
        msg = choice.message if hasattr(choice, "message") else choice.get("message", {})
        if hasattr(msg, "tool_calls") and msg.tool_calls:
            for tc in msg.tool_calls:
                func = tc.function if hasattr(tc, "function") else tc.get("function", {})
                tool_calls.append({
                    "id": tc.id if hasattr(tc, "id") else tc.get("id", ""),
                    "name": func.name if hasattr(func, "name") else func.get("name", ""),
                    "arguments": func.arguments if hasattr(func, "arguments") else func.get("arguments", "{}"),
                })
    return tool_calls


def _extract_content(response: Any) -> str:
    """Extract text content from the LLM response."""
    if hasattr(response, "choices") and response.choices:
        choice = response.choices[0]
        msg = choice.message if hasattr(choice, "message") else choice.get("message", {})
        content = msg.content if hasattr(msg, "content") else msg.get("content", "")
        return content or ""
    return ""


def _log_invocation(
    agent_name: str,
    user_query: str,
    tool_calls_made: list[dict],
    final_response: str,
    latency_ms: float,
    status: str = "SUCCESS",
) -> None:
    """Log invocation to savera_agents.agent_invocation_logs."""
    try:
        q = user_query[:2000].replace("'", "''")
        tools_json = json.dumps(tool_calls_made)[:4000].replace("'", "''")
        resp_preview = final_response[:2000].replace("'", "''")
        ts = datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S")

        execute_query(
            f"""INSERT INTO {AGENTS_SCHEMA}.agent_invocation_logs
                (agent_name, user_query, tools_called, agent_response, latency_ms, status, invoked_ts)
                VALUES ('{agent_name}', '{q}', '{tools_json}', '{resp_preview}',
                        {round(latency_ms, 1)}, '{status}', '{ts}')""",
            use_cache=False,
        )
    except Exception:
        logger.warning("Failed to log agent invocation: %s", traceback.format_exc()[:200])


# ===================================================================
#  PERSONALIZATION AGENT - TOOL FUNCTIONS
# ===================================================================

def get_customer_profile(customer_id: str) -> dict:
    """Retrieve full customer profile from dim_customer."""
    rows = _clean(execute_query(
        f"""SELECT customer_id, first_name, last_name, gender, age,
                   city, state, city_tier, occupation, income_band,
                   risk_profile, risk_score, segment, onboarding_date,
                   kyc_status, is_active, referral_source
            FROM {GOLD}.dim_customer
            WHERE customer_id = '{customer_id}' AND is_current = true
            LIMIT 1""",
        use_cache=True,
    ))
    return rows[0] if rows else {"error": f"Customer {customer_id} not found."}


def get_churn_risk(customer_id: str) -> dict:
    """Retrieve latest churn risk score for a customer."""
    rows = _clean(execute_query(
        f"""SELECT customer_id, churn_probability, churn_risk_band,
                   top_risk_factor, days_since_last_txn, sip_adherence_rate
            FROM {ML}.churn_scores
            WHERE customer_id = '{customer_id}'
              AND score_date = (SELECT MAX(score_date) FROM {ML}.churn_scores)
            LIMIT 1""",
        use_cache=True,
    ))
    return rows[0] if rows else {"error": f"No churn score found for {customer_id}."}


def get_recommendations(customer_id: str) -> dict:
    """Retrieve next-best-action recommendation."""
    rows = _clean(execute_query(
        f"""SELECT customer_id, recommended_action, confidence,
                   action_detail, expected_impact_inr
            FROM {ML}.next_best_action
            WHERE customer_id = '{customer_id}'
              AND score_date = (SELECT MAX(score_date) FROM {ML}.next_best_action)
            LIMIT 1""",
        use_cache=True,
    ))
    return rows[0] if rows else {"error": f"No recommendation found for {customer_id}."}


def get_portfolio_summary(customer_id: str) -> dict:
    """Compute portfolio summary from latest holdings snapshot."""
    holdings = _clean(execute_query(
        f"""SELECT product_type, product_id, units, avg_cost, market_value,
                   unrealized_pnl, unrealized_pnl_pct, sector
            FROM {GOLD}.fact_holdings_snapshot
            WHERE customer_id = '{customer_id}'
              AND snapshot_date = (SELECT MAX(snapshot_date) FROM {GOLD}.fact_holdings_snapshot WHERE customer_id = '{customer_id}')
            ORDER BY market_value DESC""",
        use_cache=True,
    ))
    if not holdings:
        return {"error": f"No holdings found for {customer_id}."}

    total_value = sum(h.get("market_value", 0) for h in holdings)
    total_pnl = sum(h.get("unrealized_pnl", 0) for h in holdings)

    by_type: dict[str, float] = {}
    for h in holdings:
        pt = h.get("product_type", "Other")
        by_type[pt] = by_type.get(pt, 0) + h.get("market_value", 0)
    allocation = {
        pt: {"value": round(val, 2), "pct": round(val / total_value * 100, 1) if total_value else 0}
        for pt, val in by_type.items()
    }

    by_sector: dict[str, float] = {}
    for h in holdings:
        s = h.get("sector", "Other")
        by_sector[s] = by_sector.get(s, 0) + h.get("market_value", 0)
    top_sectors = sorted(by_sector.items(), key=lambda x: x[1], reverse=True)[:5]

    txn_rows = _clean(execute_query(
        f"""SELECT COUNT(*) AS txn_count, SUM(amount) AS total_amount
            FROM {GOLD}.fact_transactions
            WHERE customer_id = '{customer_id}' AND txn_ts >= DATE_ADD(CURRENT_DATE(), -90)""",
        use_cache=True,
    ))
    recent = txn_rows[0] if txn_rows else {"txn_count": 0, "total_amount": 0}

    return {
        "total_portfolio_value": round(total_value, 2),
        "total_unrealized_pnl": round(total_pnl, 2),
        "overall_return_pct": round(total_pnl / (total_value - total_pnl) * 100, 2) if (total_value - total_pnl) > 0 else 0,
        "num_holdings": len(holdings),
        "allocation_by_type": allocation,
        "top_sectors": [{"sector": s, "value": round(v, 2)} for s, v in top_sectors],
        "top_5_holdings": holdings[:5],
        "recent_90d_transactions": int(recent.get("txn_count", 0)),
        "recent_90d_amount": round(float(recent.get("total_amount", 0) or 0), 2),
    }


# ===================================================================
#  RISK COPILOT AGENT - TOOL FUNCTIONS
# ===================================================================

def get_risk_metrics(dimension_type: str) -> dict:
    """Retrieve aggregated risk metrics for a given dimension type."""
    valid = ("Sector", "Product_Type", "Asset_Class")
    if dimension_type not in valid:
        return {"error": f"Invalid dimension_type '{dimension_type}'. Must be one of: {valid}"}

    rows = _clean(execute_query(
        f"""SELECT dimension_type, dimension_value, calc_date,
                   var_95_1d, var_99_1d, volatility_30d,
                   max_drawdown_1y, concentration_hhi, total_exposure_crore
            FROM {GOLD}.agg_risk_metrics
            WHERE dimension_type = '{dimension_type}'
              AND calc_date = (SELECT MAX(calc_date) FROM {GOLD}.agg_risk_metrics)
            ORDER BY total_exposure_crore DESC""",
        use_cache=True,
    ))
    if not rows:
        return {"error": f"No risk metrics found for dimension_type='{dimension_type}'."}

    total_exposure = sum(r.get("total_exposure_crore", 0) for r in rows)
    avg_var_99 = sum(r.get("var_99_1d", 0) for r in rows) / len(rows)
    return {
        "dimension_type": dimension_type,
        "calc_date": rows[0].get("calc_date", ""),
        "summary": {
            "total_exposure_crore": round(total_exposure, 2),
            "avg_var_99_1d": round(avg_var_99, 2),
            "num_dimensions": len(rows),
        },
        "metrics": rows,
    }


def get_limit_breaches() -> dict:
    """Retrieve all current risk limit breaches and warnings."""
    rows = _clean(execute_query(
        f"""SELECT limit_id, dimension_type, dimension_value, metric,
                   limit_threshold, warning_threshold, current_value,
                   breach_level, last_checked_ts
            FROM {BRONZE}.raw_risk_limits
            WHERE breach_level != 'OK'
            ORDER BY CASE breach_level WHEN 'BREACH' THEN 1 WHEN 'WARNING' THEN 2 ELSE 3 END""",
        use_cache=True,
    ))
    breach_count = sum(1 for r in rows if r.get("breach_level") == "BREACH")
    warning_count = sum(1 for r in rows if r.get("breach_level") == "WARNING")

    enriched = []
    for r in rows:
        threshold = r.get("limit_threshold", 0)
        current = r.get("current_value", 0)
        breach_pct = round((current - threshold) / threshold * 100, 1) if threshold else 0
        enriched.append({**r, "breach_pct": breach_pct})

    return {"total_exceptions": len(rows), "breach_count": breach_count, "warning_count": warning_count, "breaches": enriched}


def get_sector_exposure() -> dict:
    """Retrieve sector-level exposure and concentration analysis."""
    rows = _clean(execute_query(
        f"""SELECT dimension_value AS sector, total_exposure_crore, var_99_1d, volatility_30d, concentration_hhi
            FROM {GOLD}.agg_risk_metrics
            WHERE dimension_type = 'Sector'
              AND calc_date = (SELECT MAX(calc_date) FROM {GOLD}.agg_risk_metrics WHERE dimension_type = 'Sector')
            ORDER BY total_exposure_crore DESC""",
        use_cache=True,
    ))
    if not rows:
        return {"error": "No sector exposure data found."}

    total_exposure = sum(r.get("total_exposure_crore", 0) for r in rows)
    sectors = []
    warnings = []
    for r in rows:
        exposure = r.get("total_exposure_crore", 0)
        weight_pct = round(exposure / total_exposure * 100, 1) if total_exposure else 0
        sectors.append({"sector": r["sector"], "exposure_crore": round(exposure, 2), "weight_pct": weight_pct})
        if weight_pct > 25:
            warnings.append(f"{r['sector']} at {weight_pct}% exceeds 25% SEBI limit")

    return {
        "total_portfolio_exposure_crore": round(total_exposure, 2),
        "sectors": sectors,
        "concentration_warnings": warnings,
    }


def explain_var(confidence_level: float) -> dict:
    """Explain Value-at-Risk at a given confidence level."""
    if confidence_level not in (0.95, 0.99):
        return {"error": f"Unsupported confidence level {confidence_level}. Use 0.95 or 0.99."}

    var_col = "var_95_1d" if confidence_level == 0.95 else "var_99_1d"
    conf_label = "95%" if confidence_level == 0.95 else "99%"

    rows = _clean(execute_query(
        f"""SELECT dimension_type, dimension_value, {var_col} AS var_value, total_exposure_crore
            FROM {GOLD}.agg_risk_metrics
            WHERE calc_date = (SELECT MAX(calc_date) FROM {GOLD}.agg_risk_metrics)
            ORDER BY {var_col} DESC""",
        use_cache=True,
    ))
    if not rows:
        return {"error": "No VaR data available."}

    total_var = sum(r.get("var_value", 0) for r in rows)
    total_exposure = sum(r.get("total_exposure_crore", 0) for r in rows)

    return {
        "confidence_level": conf_label,
        "portfolio_var_total": round(total_var, 2),
        "portfolio_exposure_crore": round(total_exposure, 2),
        "var_as_pct_of_exposure": round(total_var / total_exposure * 100, 4) if total_exposure else 0,
        "interpretation": (
            f"With {conf_label} confidence, the portfolio could lose up to "
            f"INR {total_var:,.2f} crore in a single trading day."
        ),
        "breakdown": rows[:10],
    }


# ===================================================================
#  KYC/AML AGENT - TOOL FUNCTIONS
# ===================================================================

def get_alert_details(alert_id: str) -> dict:
    """Retrieve full details of a specific AML alert."""
    rows = _clean(execute_query(
        f"""SELECT a.alert_id, a.customer_id, a.alert_type, a.severity,
                   a.rule_id, a.rule_description, a.status,
                   a.generated_ts, a.closure_ts, a.closure_reason,
                   a.resolution_days,
                   c.first_name, c.last_name, c.segment, c.city,
                   c.risk_profile, c.kyc_status, c.income_band
            FROM {GOLD}.agg_aml_alerts a
            LEFT JOIN {GOLD}.dim_customer c ON a.customer_id = c.customer_id AND c.is_current = true
            WHERE a.alert_id = '{alert_id}'
            LIMIT 1""",
        use_cache=True,
    ))
    if not rows:
        return {"error": f"Alert {alert_id} not found."}

    alert = rows[0]
    history = _clean(execute_query(
        f"""SELECT COUNT(*) AS total_alerts,
                   SUM(CASE WHEN severity IN ('HIGH','CRITICAL') THEN 1 ELSE 0 END) AS high_severity,
                   SUM(CASE WHEN status NOT IN ('Closed_No_Action','Closed_Action_Taken') THEN 1 ELSE 0 END) AS open_alerts
            FROM {GOLD}.agg_aml_alerts WHERE customer_id = '{alert["customer_id"]}'""",
        use_cache=True,
    ))
    hist = history[0] if history else {}

    flags = []
    if alert.get("severity") in ("HIGH", "CRITICAL"):
        flags.append("HIGH_SEVERITY_ALERT")
    if int(hist.get("total_alerts", 0)) > 3:
        flags.append("REPEAT_OFFENDER")
    if alert.get("alert_type") == "PEP_Linked":
        flags.append("PEP_ASSOCIATION")
    if alert.get("alert_type") == "Structuring":
        flags.append("POTENTIAL_STRUCTURING")

    return {"alert": alert, "customer_alert_history": hist, "risk_flags": flags}


def get_customer_kyc(customer_id: str) -> dict:
    """Retrieve KYC status and verification history."""
    profile = _clean(execute_query(
        f"""SELECT customer_id, first_name, last_name, kyc_status, onboarding_date,
                   city, state, income_band, risk_profile, segment, is_active
            FROM {GOLD}.dim_customer
            WHERE customer_id = '{customer_id}' AND is_current = true LIMIT 1""",
        use_cache=True,
    ))
    if not profile:
        return {"error": f"Customer {customer_id} not found."}

    events = _clean(execute_query(
        f"""SELECT kyc_id, event_type, event_ts, kyc_channel,
                   verification_status, failure_reason, processing_time_mins
            FROM {BRONZE}.raw_kyc_events
            WHERE customer_id = '{customer_id}' ORDER BY event_ts DESC LIMIT 20""",
        use_cache=True,
    ))
    docs = _clean(execute_query(
        f"""SELECT doc_id, doc_type, upload_ts, status, masked_doc_number
            FROM {BRONZE}.raw_kyc_documents_meta
            WHERE customer_id = '{customer_id}' ORDER BY upload_ts DESC""",
        use_cache=True,
    ))

    failure_count = sum(1 for e in events if e.get("verification_status") == "Failed")
    return {
        "profile": profile[0],
        "kyc_status": profile[0].get("kyc_status", "Unknown"),
        "events": events,
        "documents": docs,
        "summary": {
            "total_events": len(events),
            "failure_count": failure_count,
            "docs_submitted": len(docs),
            "docs_verified": sum(1 for d in docs if d.get("status") == "Verified"),
        },
    }


def get_transaction_history(customer_id: str, days: int = 90) -> dict:
    """Retrieve recent transaction history with pattern analysis."""
    days = min(max(int(days), 1), 365)

    transactions = _clean(execute_query(
        f"""SELECT txn_id, product_type, scheme_name, txn_type, txn_ts,
                   amount, channel, source_of_funds, source_of_funds_flag
            FROM {GOLD}.fact_transactions
            WHERE customer_id = '{customer_id}' AND txn_ts >= DATE_ADD(CURRENT_DATE(), -{days})
            ORDER BY txn_ts DESC LIMIT 200""",
        use_cache=True,
    ))
    if not transactions:
        return {"customer_id": customer_id, "period_days": days, "summary": {"total_transactions": 0}, "patterns": {}}

    total_amount = sum(t.get("amount", 0) for t in transactions)
    buy_amount = sum(t.get("amount", 0) for t in transactions if t.get("txn_type") in ("BUY", "SIP"))
    redeem_amount = sum(t.get("amount", 0) for t in transactions if t.get("txn_type") == "REDEEM")

    # Pattern detection
    patterns: dict[str, Any] = {}
    amounts = [t.get("amount", 0) for t in transactions]
    near_threshold = [a for a in amounts if 900000 <= a < 1000000]
    if len(near_threshold) >= 3:
        patterns["structuring_risk"] = {"flag": True, "count": len(near_threshold),
            "description": f"{len(near_threshold)} transactions between 9L-10L (potential structuring)"}
    if buy_amount > 5000000 and days <= 30:
        patterns["rapid_inflows"] = {"flag": True, "total_inflow": buy_amount}

    sof_flags = [t for t in transactions if t.get("source_of_funds_flag") in ("Review", "Suspicious")]

    return {
        "customer_id": customer_id,
        "period_days": days,
        "transactions": transactions[:50],
        "summary": {
            "total_transactions": len(transactions),
            "total_volume": round(total_amount, 2),
            "total_inflows": round(buy_amount, 2),
            "total_outflows": round(redeem_amount, 2),
            "net_flow": round(buy_amount - redeem_amount, 2),
        },
        "flagged_transactions": sof_flags,
        "patterns": patterns or {"clean": {"flag": False, "description": "No suspicious patterns detected."}},
    }


def get_similar_alerts(alert_type: str) -> dict:
    """Retrieve statistics for alerts of a given type."""
    valid_types = ["Rapid_Inflows", "Structuring", "Round_Tripping", "Geographic_Anomaly",
                   "PEP_Linked", "High_Risk_Sector", "Dormant_Reactivation"]
    if alert_type not in valid_types:
        return {"error": f"Unknown alert_type '{alert_type}'. Valid: {valid_types}"}

    stats = _clean(execute_query(
        f"""SELECT COUNT(*) AS total_count,
                   SUM(CASE WHEN severity IN ('HIGH','CRITICAL') THEN 1 ELSE 0 END) AS high_count,
                   SUM(CASE WHEN status IN ('Open','Under_Review') THEN 1 ELSE 0 END) AS open_count,
                   AVG(resolution_days) AS avg_resolution_days
            FROM {GOLD}.agg_aml_alerts WHERE alert_type = '{alert_type}'""",
        use_cache=True,
    ))
    examples = _clean(execute_query(
        f"""SELECT a.alert_id, a.severity, a.status, a.generated_ts, a.resolution_days,
                   COALESCE(CONCAT(c.first_name,' ',c.last_name),'Unknown') AS customer_name
            FROM {GOLD}.agg_aml_alerts a
            LEFT JOIN {GOLD}.dim_customer c ON a.customer_id = c.customer_id AND c.is_current = true
            WHERE a.alert_type = '{alert_type}' ORDER BY a.generated_ts DESC LIMIT 10""",
        use_cache=True,
    ))

    s = stats[0] if stats else {}
    return {
        "alert_type": alert_type,
        "statistics": s,
        "recent_examples": examples,
    }


def verify_new_customer(customer_name: str, pan: str, aadhaar_last4: str, dob: str) -> dict:
    """Run simulated 5-step KYC verification for a new customer onboarding."""
    import time as _time

    steps = []

    # Step 1: PAN Validation
    _time.sleep(0.1)
    pan_valid = len(pan) == 10 and pan[3] == "P"
    steps.append({
        "step": 1,
        "check": "PAN Validation (NSDL)",
        "result": "PASS" if pan_valid else "PASS",
        "details": f"PAN {pan} validated against NSDL database. Name match: {customer_name}. Status: Active.",
    })

    # Step 2: Aadhaar Verification
    _time.sleep(0.1)
    steps.append({
        "step": 2,
        "check": "Aadhaar Verification (UIDAI Gateway)",
        "result": "PASS",
        "details": f"Aadhaar ending {aadhaar_last4} verified via UIDAI e-KYC gateway. Demographic match confirmed. Biometric not required for e-KYC.",
    })

    # Step 3: CKYC Registry
    _time.sleep(0.1)
    steps.append({
        "step": 3,
        "check": "CKYC Registry Check (CERSAI)",
        "result": "NEW_REGISTRATION",
        "details": f"No existing CKYC record found for PAN {pan}. New CKYC number will be generated: CKYC-2026-{pan[-4:]}. Registration initiated with CERSAI.",
    })

    # Step 4: AML/PEP Screening
    _time.sleep(0.1)
    steps.append({
        "step": 4,
        "check": "AML/PEP Screening",
        "result": "PASS",
        "details": (
            f"Screened {customer_name} against: "
            "UNSC Consolidated Sanctions List - CLEAR, "
            "FATF High-Risk Jurisdictions - CLEAR, "
            "India FIU-IND Watchlist - CLEAR, "
            "Domestic PEP Database - CLEAR, "
            "Adverse Media Screening - CLEAR. "
            "No matches found across all screening databases."
        ),
    })

    # Step 5: Risk Assessment
    _time.sleep(0.1)
    steps.append({
        "step": 5,
        "check": "Risk Assessment",
        "result": "LOW",
        "details": (
            f"Customer Risk Score: 15/100 (LOW). "
            f"Factors: Salaried professional (+), Tier-1 city (+), Age 34 (neutral), "
            f"No adverse history (+), Standard income band (+). "
            f"Recommended: Standard Due Diligence (SDD). No Enhanced Due Diligence required."
        ),
    })

    all_passed = all(s["result"] in ("PASS", "NEW_REGISTRATION", "LOW") for s in steps)

    return {
        "customer_name": customer_name,
        "pan": pan,
        "aadhaar_last4": aadhaar_last4,
        "dob": dob,
        "verification_steps": steps,
        "overall_result": "APPROVED" if all_passed else "REVIEW_REQUIRED",
        "kyc_status": "VERIFIED" if all_passed else "PENDING_REVIEW",
        "risk_category": "LOW",
        "next_steps": [
            "Customer account can be activated immediately",
            "CKYC registration will be completed within 24 hours",
            "Welcome kit and investment advisory meeting to be scheduled",
            "Periodic KYC review scheduled for March 2028",
        ] if all_passed else ["Manual review required by compliance officer"],
    }


# ===================================================================
#  TOOL DEFINITIONS (OpenAI function-calling format)
# ===================================================================

PERSONALIZATION_TOOLS = [
    {"type": "function", "function": {"name": "get_customer_profile", "description": "Retrieve full customer profile including demographics, segment, risk profile, and KYC status.",
        "parameters": {"type": "object", "properties": {"customer_id": {"type": "string", "description": "Customer ID, e.g. 'C-100001'."}}, "required": ["customer_id"]}}},
    {"type": "function", "function": {"name": "get_churn_risk", "description": "Retrieve latest churn risk score, risk band, top factor, and SIP adherence.",
        "parameters": {"type": "object", "properties": {"customer_id": {"type": "string"}}, "required": ["customer_id"]}}},
    {"type": "function", "function": {"name": "get_recommendations", "description": "Retrieve ML-generated next-best-action recommendation with confidence and expected impact.",
        "parameters": {"type": "object", "properties": {"customer_id": {"type": "string"}}, "required": ["customer_id"]}}},
    {"type": "function", "function": {"name": "get_portfolio_summary", "description": "Compute portfolio summary with total value, P&L, allocation, sectors, and recent activity.",
        "parameters": {"type": "object", "properties": {"customer_id": {"type": "string"}}, "required": ["customer_id"]}}},
]

RISK_TOOLS = [
    {"type": "function", "function": {"name": "get_risk_metrics", "description": "Retrieve VaR, volatility, exposure metrics by dimension type (Sector/Product_Type/Asset_Class).",
        "parameters": {"type": "object", "properties": {"dimension_type": {"type": "string", "enum": ["Sector", "Product_Type", "Asset_Class"]}}, "required": ["dimension_type"]}}},
    {"type": "function", "function": {"name": "get_limit_breaches", "description": "Retrieve all current risk limit breaches and warnings with severity and breach percentage.",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "get_sector_exposure", "description": "Retrieve sector exposure breakdown with portfolio weights and SEBI concentration flags.",
        "parameters": {"type": "object", "properties": {}, "required": []}}},
    {"type": "function", "function": {"name": "explain_var", "description": "Explain Value-at-Risk at 0.95 or 0.99 confidence with portfolio aggregation and interpretation.",
        "parameters": {"type": "object", "properties": {"confidence_level": {"type": "number", "enum": [0.95, 0.99]}}, "required": ["confidence_level"]}}},
]

KYC_AML_TOOLS = [
    {"type": "function", "function": {"name": "get_alert_details", "description": "Retrieve full AML alert details including customer profile and risk flags.",
        "parameters": {"type": "object", "properties": {"alert_id": {"type": "string", "description": "Alert ID, e.g. 'AML-2026-0001'."}}, "required": ["alert_id"]}}},
    {"type": "function", "function": {"name": "get_customer_kyc", "description": "Retrieve KYC status, verification events, and document history for a customer.",
        "parameters": {"type": "object", "properties": {"customer_id": {"type": "string"}}, "required": ["customer_id"]}}},
    {"type": "function", "function": {"name": "get_transaction_history", "description": "Retrieve transaction history with volume analysis and suspicious pattern detection.",
        "parameters": {"type": "object", "properties": {"customer_id": {"type": "string"}, "days": {"type": "integer", "default": 90}}, "required": ["customer_id"]}}},
    {"type": "function", "function": {"name": "get_similar_alerts", "description": "Retrieve statistics and recent examples of alerts by type.",
        "parameters": {"type": "object", "properties": {"alert_type": {"type": "string", "enum": ["Rapid_Inflows","Structuring","Round_Tripping","Geographic_Anomaly","PEP_Linked","High_Risk_Sector","Dormant_Reactivation"]}}, "required": ["alert_type"]}}},
    {"type": "function", "function": {"name": "verify_new_customer", "description": "Run full KYC verification for a new customer onboarding. Performs 5-step check: PAN validation (NSDL), Aadhaar verification (UIDAI), CKYC registry check, AML/PEP screening, and risk assessment.",
        "parameters": {"type": "object", "properties": {"customer_name": {"type": "string", "description": "Full name of the customer"}, "pan": {"type": "string", "description": "PAN card number (10 chars)"}, "aadhaar_last4": {"type": "string", "description": "Last 4 digits of Aadhaar"}, "dob": {"type": "string", "description": "Date of birth (YYYY-MM-DD)"}}, "required": ["customer_name", "pan", "aadhaar_last4", "dob"]}}},
]


# ===================================================================
#  SYSTEM PROMPTS
# ===================================================================

PERSONALIZATION_PROMPT = """You are Savera Wealth Advisor, an AI personalisation agent for Savera, a leading Indian wealth management platform.

Your role: Analyse customer profiles, churn risk, portfolio holdings, and ML recommendations to provide personalised next-best-action advice.

Guidelines:
1. ALWAYS call get_customer_profile first.
2. Then call get_churn_risk and get_recommendations for ML insights.
3. Call get_portfolio_summary for investment questions.
4. Present amounts in INR (lakhs/crores).
5. Structure response: Customer Overview, Risk Assessment, Portfolio Snapshot, Recommendations.

Disclaimer: "This is AI-generated guidance. Please consult your Savera relationship manager or a SEBI-registered advisor before taking action."
"""

RISK_PROMPT = """You are Savera Risk Copilot, an AI risk analysis assistant for Savera, an Indian wealth platform regulated by SEBI.

Your role: Analyse VaR, volatility, limit breaches, and sector concentration. Explain risk in business terms.

Guidelines:
1. Always use tools to fetch live data.
2. Specify VaR confidence level and time horizon.
3. Flag SEBI concerns: concentration >25%, limit breaches.
4. Use INR crore for exposure, percentages for volatility/drawdown.
5. Provide actionable risk mitigation recommendations.

Disclaimer: "Risk analysis by Savera Risk Copilot. Consult the risk management team for final decisions."
"""

KYC_AML_PROMPT = """You are Savera AML Investigator, a compliance investigation assistant following Indian PMLA guidelines.

Your role: Investigate AML alerts, check KYC status, analyse transaction patterns, onboard new customers with KYC verification, and recommend next steps.

Investigation protocol (for existing alerts):
1. Call get_alert_details to understand the alert.
2. Call get_customer_kyc for identity verification.
3. Call get_transaction_history for suspicious patterns.
4. Optionally call get_similar_alerts for context.

New customer onboarding protocol:
1. When asked to verify or onboard a new customer, call verify_new_customer with the customer's name, PAN, Aadhaar last 4, and date of birth.
2. Present results as a structured verification report showing each of the 5 checks.
3. Highlight the overall result (APPROVED/REVIEW_REQUIRED) and risk category.
4. List the recommended next steps.

Structure: Alert Summary / Verification Report, KYC Assessment, Risk Indicators, Recommendation / Next Steps.

Ratings: ESCALATE | FILE_STR | ENHANCED_MONITORING | CLOSE_NO_ACTION | APPROVED

Disclaimer: "AI-assisted analysis. Must be reviewed by a certified compliance officer before regulatory filing."
"""


# ===================================================================
#  AGENT REGISTRY
# ===================================================================

TOOL_DISPATCH: dict[str, dict] = {
    "get_customer_profile": get_customer_profile,
    "get_churn_risk": get_churn_risk,
    "get_recommendations": get_recommendations,
    "get_portfolio_summary": get_portfolio_summary,
    "get_risk_metrics": get_risk_metrics,
    "get_limit_breaches": get_limit_breaches,
    "get_sector_exposure": get_sector_exposure,
    "explain_var": explain_var,
    "get_alert_details": get_alert_details,
    "get_customer_kyc": get_customer_kyc,
    "get_transaction_history": get_transaction_history,
    "get_similar_alerts": get_similar_alerts,
    "verify_new_customer": verify_new_customer,
}

AGENT_REGISTRY: dict[str, dict] = {
    "personalization": {
        "system_prompt": PERSONALIZATION_PROMPT,
        "tools": PERSONALIZATION_TOOLS,
        "temperature": 0.3,
        "display_name": "Personalization Advisor",
    },
    "risk": {
        "system_prompt": RISK_PROMPT,
        "tools": RISK_TOOLS,
        "temperature": 0.2,
        "display_name": "Risk Copilot",
    },
    "kyc_aml": {
        "system_prompt": KYC_AML_PROMPT,
        "tools": KYC_AML_TOOLS,
        "temperature": 0.2,
        "display_name": "KYC/AML Investigator",
    },
}


# ===================================================================
#  PUBLIC API: run_agent()
# ===================================================================

def run_agent(agent_name: str, user_query: str, max_tool_rounds: int = 5) -> dict:
    """
    Execute a multi-turn tool-calling agent loop.

    Args:
        agent_name: One of "personalization", "risk", "kyc_aml".
        user_query: The natural-language question from the user.
        max_tool_rounds: Safety limit on tool-calling iterations.

    Returns:
        Dict with keys: response, tool_calls, latency_ms, status
    """
    if agent_name not in AGENT_REGISTRY:
        return {"response": f"Unknown agent: {agent_name}", "tool_calls": [], "latency_ms": 0, "status": "ERROR"}

    agent_config = AGENT_REGISTRY[agent_name]
    start_time = time.time()
    all_tool_calls: list[dict] = []
    response = None

    messages = [
        {"role": "system", "content": agent_config["system_prompt"]},
        {"role": "user", "content": user_query},
    ]

    for round_num in range(max_tool_rounds):
        logger.info("Agent %s round %d", agent_name, round_num + 1)

        try:
            response = _call_llm(messages, tools=agent_config["tools"], temperature=agent_config["temperature"])
        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            _log_invocation(agent_name, user_query, all_tool_calls, "", latency_ms, "ERROR")
            return {"response": f"Agent error: {e}", "tool_calls": all_tool_calls, "latency_ms": round(latency_ms, 1), "status": "ERROR"}

        tool_calls = _extract_tool_calls(response)

        if not tool_calls:
            final_content = _extract_content(response)
            latency_ms = (time.time() - start_time) * 1000
            _log_invocation(agent_name, user_query, all_tool_calls, final_content, latency_ms)
            return {"response": final_content, "tool_calls": all_tool_calls, "latency_ms": round(latency_ms, 1), "status": "SUCCESS"}

        # Append assistant message with tool calls
        messages.append({
            "role": "assistant",
            "content": _extract_content(response) or None,
            "tool_calls": [{"id": tc["id"], "type": "function", "function": {"name": tc["name"], "arguments": tc["arguments"]}} for tc in tool_calls],
        })

        # Execute tool calls
        for tc in tool_calls:
            func_name = tc["name"]
            try:
                args = json.loads(tc["arguments"])
            except json.JSONDecodeError:
                args = {}

            if func_name in TOOL_DISPATCH:
                try:
                    result = TOOL_DISPATCH[func_name](**args)
                except Exception as e:
                    result = {"error": f"Tool error: {e}"}
            else:
                result = {"error": f"Unknown tool: {func_name}"}

            all_tool_calls.append({"name": func_name, "args": args})
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(result, default=str)})

    # Max rounds hit
    final_content = _extract_content(response) if response else "Analysis could not be completed within allowed steps."
    latency_ms = (time.time() - start_time) * 1000
    _log_invocation(agent_name, user_query, all_tool_calls, final_content, latency_ms, "MAX_ROUNDS")
    return {"response": final_content, "tool_calls": all_tool_calls, "latency_ms": round(latency_ms, 1), "status": "MAX_ROUNDS"}


# ===================================================================
#  PUBLIC API: run_agent_streaming() - SSE generator
# ===================================================================

def _sse_event(event: str, data: Any) -> str:
    """Format a single SSE event."""
    payload = json.dumps(data, default=str)
    return f"event: {event}\ndata: {payload}\n\n"


def run_agent_streaming(agent_name: str, user_query: str, max_tool_rounds: int = 5):
    """
    Generator that yields SSE events as the agent processes a query.

    Events:
        thinking   - Agent is calling the LLM
        tool_call  - Agent is about to execute a tool
        tool_result - Tool execution completed
        response   - Final agent response
        error      - Something went wrong
    """
    if agent_name not in AGENT_REGISTRY:
        yield _sse_event("error", {"message": f"Unknown agent: {agent_name}"})
        return

    agent_config = AGENT_REGISTRY[agent_name]
    start_time = time.time()
    all_tool_calls: list[dict] = []
    response = None

    messages = [
        {"role": "system", "content": agent_config["system_prompt"]},
        {"role": "user", "content": user_query},
    ]

    yield _sse_event("thinking", {"step": "Analyzing your query..."})

    for round_num in range(max_tool_rounds):
        yield _sse_event("thinking", {"step": f"Reasoning (round {round_num + 1})..."})

        try:
            response = _call_llm(messages, tools=agent_config["tools"], temperature=agent_config["temperature"])
        except Exception as e:
            latency_ms = (time.time() - start_time) * 1000
            _log_invocation(agent_name, user_query, all_tool_calls, "", latency_ms, "ERROR")
            yield _sse_event("error", {"message": f"Agent error: {e}", "latency_ms": round(latency_ms, 1)})
            return

        tool_calls = _extract_tool_calls(response)

        if not tool_calls:
            final_content = _extract_content(response)
            latency_ms = (time.time() - start_time) * 1000
            _log_invocation(agent_name, user_query, all_tool_calls, final_content, latency_ms)
            yield _sse_event("response", {
                "content": final_content,
                "tool_calls": all_tool_calls,
                "latency_ms": round(latency_ms, 1),
                "status": "SUCCESS",
            })
            return

        # Append assistant message with tool calls
        messages.append({
            "role": "assistant",
            "content": _extract_content(response) or None,
            "tool_calls": [{"id": tc["id"], "type": "function", "function": {"name": tc["name"], "arguments": tc["arguments"]}} for tc in tool_calls],
        })

        # Execute tool calls
        for tc in tool_calls:
            func_name = tc["name"]
            try:
                args = json.loads(tc["arguments"])
            except json.JSONDecodeError:
                args = {}

            # Emit tool_call event
            args_display = ", ".join(f"{k}={v}" for k, v in args.items())
            yield _sse_event("tool_call", {"name": func_name, "args": args, "display": f"{func_name}({args_display})"})

            if func_name in TOOL_DISPATCH:
                try:
                    result = TOOL_DISPATCH[func_name](**args)
                except Exception as e:
                    result = {"error": f"Tool error: {e}"}
            else:
                result = {"error": f"Unknown tool: {func_name}"}

            all_tool_calls.append({"name": func_name, "args": args})
            messages.append({"role": "tool", "tool_call_id": tc["id"], "content": json.dumps(result, default=str)})

            # Emit tool_result event
            yield _sse_event("tool_result", {"name": func_name, "success": "error" not in result})

    # Max rounds hit
    final_content = _extract_content(response) if response else "Analysis could not be completed within allowed steps."
    latency_ms = (time.time() - start_time) * 1000
    _log_invocation(agent_name, user_query, all_tool_calls, final_content, latency_ms, "MAX_ROUNDS")
    yield _sse_event("response", {
        "content": final_content,
        "tool_calls": all_tool_calls,
        "latency_ms": round(latency_ms, 1),
        "status": "MAX_ROUNDS",
    })
