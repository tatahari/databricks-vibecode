# Databricks notebook source
# MAGIC %md
# MAGIC # Savera KYC/AML Investigator Agent
# MAGIC
# MAGIC **Purpose:** Investigate AML alerts, check KYC status, analyse transaction
# MAGIC patterns, and provide investigation summaries following Indian PMLA (Prevention
# MAGIC of Money Laundering Act) guidelines using Databricks Foundation Model APIs.
# MAGIC
# MAGIC The agent queries AML alert data, KYC funnel metrics, and transaction histories
# MAGIC from Unity Catalog, then uses Meta Llama 3.3 70B to produce structured
# MAGIC investigation reports.
# MAGIC
# MAGIC **Tables used:**
# MAGIC | Layer | Table |
# MAGIC |-------|-------|
# MAGIC | Gold  | `agg_aml_alerts`, `agg_kyc_funnel`, `dim_customer`, `fact_transactions` |
# MAGIC | Agents | `agent_invocation_logs` |

# COMMAND ----------

# MAGIC %pip install databricks-sdk databricks-sql-connector --quiet
# MAGIC dbutils.library.restartPython()

# COMMAND ----------

import json
import logging
import os
import time
import traceback
from datetime import datetime, date, timedelta
from decimal import Decimal
from typing import Any, Optional

from databricks.sdk import WorkspaceClient

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
logger = logging.getLogger("kyc_aml_agent")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Configuration

# COMMAND ----------

CATALOG = os.environ.get("CATALOG", "sree_lakebase_catalog")
GOLD = f"{CATALOG}.savera_gold"
BRONZE = f"{CATALOG}.savera_bronze"
AGENTS = f"{CATALOG}.savera_agents"
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "d70afe7625a1508e")

MODEL_ENDPOINT = "databricks-meta-llama-3-3-70b-instruct"
MAX_TOKENS = 2048
TEMPERATURE = 0.2

# COMMAND ----------

# MAGIC %md
# MAGIC ## SQL Connection Helper

# COMMAND ----------

_workspace_client: Optional[WorkspaceClient] = None
_sql_connection = None


def _get_workspace_client() -> WorkspaceClient:
    """Return a cached WorkspaceClient singleton."""
    global _workspace_client
    if _workspace_client is None:
        _workspace_client = WorkspaceClient()
        logger.info("WorkspaceClient initialised (host=%s)", _workspace_client.config.host)
    return _workspace_client


def _get_sql_connection():
    """Return a persistent SQL connection with auto-reconnect."""
    global _sql_connection
    from databricks import sql as databricks_sql

    if _sql_connection is not None:
        try:
            with _sql_connection.cursor() as cur:
                cur.execute("SELECT 1")
            return _sql_connection
        except Exception:
            logger.warning("SQL connection stale, reconnecting...")
            try:
                _sql_connection.close()
            except Exception:
                pass
            _sql_connection = None

    w = _get_workspace_client()
    host = w.config.host
    for prefix in ("https://", "http://"):
        if host.startswith(prefix):
            host = host[len(prefix):]
            break

    _sql_connection = databricks_sql.connect(
        server_hostname=host,
        http_path=f"/sql/1.0/warehouses/{WAREHOUSE_ID}",
        access_token=w.config.token,
        catalog=CATALOG,
    )
    logger.info("SQL connection established")
    return _sql_connection


def execute_query(query: str) -> list[dict]:
    """Execute a SQL query and return results as a list of dicts."""
    try:
        conn = _get_sql_connection()
        with conn.cursor() as cursor:
            cursor.execute(query)
            columns = [desc[0] for desc in cursor.description] if cursor.description else []
            rows = cursor.fetchall()
            return [dict(zip(columns, row)) for row in rows]
    except Exception:
        logger.exception("SQL query failed: %s", query[:200])
        global _sql_connection
        _sql_connection = None
        return []


def _serialise(value: Any) -> Any:
    """Make a value JSON-safe."""
    if isinstance(value, Decimal):
        return float(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, timedelta):
        return value.total_seconds()
    return value


def _clean_rows(rows: list[dict]) -> list[dict]:
    """Serialise all values in a list of row dicts for JSON output."""
    return [{k: _serialise(v) for k, v in row.items()} for row in rows]

# COMMAND ----------

# MAGIC %md
# MAGIC ## Tool Functions

# COMMAND ----------

def get_alert_details(alert_id: str) -> dict:
    """
    Retrieve full details of a specific AML alert by its ID.

    Args:
        alert_id: The alert identifier (e.g. 'AML-2026-0001').

    Returns:
        A dict with alert metadata including type, severity, rule info,
        customer details, status, resolution timeline, and associated
        customer profile information.
    """
    alert_query = f"""
        SELECT a.alert_id, a.customer_id, a.alert_type, a.severity,
               a.rule_id, a.rule_description, a.status,
               a.generated_ts, a.closure_ts, a.closure_reason,
               a.reviewer_id, a.resolution_days,
               c.first_name, c.last_name, c.segment, c.city,
               c.risk_profile, c.kyc_status, c.income_band
        FROM {GOLD}.agg_aml_alerts a
        LEFT JOIN {GOLD}.dim_customer c
          ON a.customer_id = c.customer_id AND c.is_current = true
        WHERE a.alert_id = '{alert_id}'
        LIMIT 1
    """
    rows = _clean_rows(execute_query(alert_query))
    if not rows:
        return {"error": f"Alert {alert_id} not found."}

    alert = rows[0]

    # Get count of other alerts for the same customer
    history_query = f"""
        SELECT COUNT(*) AS total_alerts,
               SUM(CASE WHEN severity IN ('HIGH', 'CRITICAL') THEN 1 ELSE 0 END) AS high_severity_alerts,
               SUM(CASE WHEN status NOT IN ('Closed_No_Action', 'Closed_Action_Taken') THEN 1 ELSE 0 END) AS open_alerts
        FROM {GOLD}.agg_aml_alerts
        WHERE customer_id = '{alert["customer_id"]}'
    """
    history = _clean_rows(execute_query(history_query))
    alert_history = history[0] if history else {"total_alerts": 0, "high_severity_alerts": 0, "open_alerts": 0}

    return {
        "alert": alert,
        "customer_alert_history": alert_history,
        "risk_flags": _compute_risk_flags(alert, alert_history),
    }


def _compute_risk_flags(alert: dict, history: dict) -> list[str]:
    """Compute risk flags based on alert and customer history."""
    flags = []
    if alert.get("severity") in ("HIGH", "CRITICAL"):
        flags.append("HIGH_SEVERITY_ALERT")
    if int(history.get("total_alerts", 0)) > 3:
        flags.append("REPEAT_OFFENDER")
    if int(history.get("high_severity_alerts", 0)) > 1:
        flags.append("MULTIPLE_HIGH_SEVERITY")
    if int(history.get("open_alerts", 0)) > 1:
        flags.append("MULTIPLE_OPEN_ALERTS")
    if alert.get("kyc_status") != "Active":
        flags.append("KYC_NOT_ACTIVE")
    if alert.get("alert_type") == "PEP_Linked":
        flags.append("PEP_ASSOCIATION")
    if alert.get("alert_type") == "Structuring":
        flags.append("POTENTIAL_STRUCTURING")
    return flags


def get_customer_kyc(customer_id: str) -> dict:
    """
    Retrieve comprehensive KYC status and verification history for a customer.

    Args:
        customer_id: The customer identifier.

    Returns:
        A dict with current KYC status, customer profile, verification event
        history, and KYC funnel metrics for the customer's channel.
    """
    # Customer profile with KYC status
    profile_query = f"""
        SELECT customer_id, first_name, last_name, kyc_status,
               onboarding_date, city, state, income_band, risk_profile,
               segment, is_active
        FROM {GOLD}.dim_customer
        WHERE customer_id = '{customer_id}' AND is_current = true
        LIMIT 1
    """
    profile_rows = _clean_rows(execute_query(profile_query))
    if not profile_rows:
        return {"error": f"Customer {customer_id} not found."}
    profile = profile_rows[0]

    # KYC events timeline
    kyc_events_query = f"""
        SELECT kyc_id, event_type, event_ts, kyc_channel,
               verification_status, failure_reason,
               reviewer_id, processing_time_mins
        FROM {BRONZE}.raw_kyc_events
        WHERE customer_id = '{customer_id}'
        ORDER BY event_ts DESC
        LIMIT 20
    """
    events = _clean_rows(execute_query(kyc_events_query))

    # KYC documents
    docs_query = f"""
        SELECT doc_id, doc_type, upload_ts, status,
               masked_doc_number, issuing_authority, expiry_date
        FROM {BRONZE}.raw_kyc_documents_meta
        WHERE customer_id = '{customer_id}'
        ORDER BY upload_ts DESC
    """
    docs = _clean_rows(execute_query(docs_query))

    # Summary stats
    failure_count = sum(1 for e in events if e.get("verification_status") == "Failed")
    total_processing_time = sum(e.get("processing_time_mins", 0) for e in events)
    avg_processing = round(total_processing_time / len(events), 1) if events else 0

    return {
        "profile": profile,
        "kyc_status": profile.get("kyc_status", "Unknown"),
        "events": events,
        "documents": docs,
        "summary": {
            "total_kyc_events": len(events),
            "failure_count": failure_count,
            "avg_processing_time_mins": avg_processing,
            "docs_submitted": len(docs),
            "docs_verified": sum(1 for d in docs if d.get("status") == "Verified"),
            "docs_rejected": sum(1 for d in docs if d.get("status") == "Rejected"),
        },
    }


def get_transaction_history(customer_id: str, days: int = 90) -> dict:
    """
    Retrieve recent transaction history for a customer with pattern analysis.

    Args:
        customer_id: The customer identifier.
        days: Number of days of history to retrieve (default 90, max 365).

    Returns:
        A dict with transaction list, volume summary, channel breakdown,
        and suspicious pattern indicators.
    """
    days = min(max(int(days), 1), 365)

    txn_query = f"""
        SELECT txn_id, product_type, product_id, scheme_name,
               txn_type, txn_ts, amount, nav, units,
               channel, source_of_funds, source_of_funds_flag
        FROM {GOLD}.fact_transactions
        WHERE customer_id = '{customer_id}'
          AND txn_ts >= DATE_ADD(CURRENT_DATE(), -{days})
        ORDER BY txn_ts DESC
        LIMIT 200
    """
    transactions = _clean_rows(execute_query(txn_query))

    if not transactions:
        return {
            "customer_id": customer_id,
            "period_days": days,
            "transactions": [],
            "summary": {"total_transactions": 0},
            "patterns": {"note": "No transactions found in the period."},
        }

    # Summary statistics
    total_amount = sum(t.get("amount", 0) for t in transactions)
    buy_amount = sum(t.get("amount", 0) for t in transactions if t.get("txn_type") in ("BUY", "SIP"))
    redeem_amount = sum(t.get("amount", 0) for t in transactions if t.get("txn_type") == "REDEEM")

    # Channel breakdown
    by_channel: dict[str, int] = {}
    for t in transactions:
        ch = t.get("channel", "Unknown")
        by_channel[ch] = by_channel.get(ch, 0) + 1

    # Transaction type breakdown
    by_type: dict[str, dict] = {}
    for t in transactions:
        tt = t.get("txn_type", "Unknown")
        if tt not in by_type:
            by_type[tt] = {"count": 0, "total_amount": 0}
        by_type[tt]["count"] += 1
        by_type[tt]["total_amount"] += t.get("amount", 0)

    # Suspicious pattern detection
    patterns = _detect_suspicious_patterns(transactions, days)

    # Source of funds analysis
    sof_flags = [t for t in transactions if t.get("source_of_funds_flag") in ("Review", "Suspicious")]

    return {
        "customer_id": customer_id,
        "period_days": days,
        "transactions": transactions[:50],  # Return top 50 for context
        "summary": {
            "total_transactions": len(transactions),
            "total_volume": round(total_amount, 2),
            "total_inflows": round(buy_amount, 2),
            "total_outflows": round(redeem_amount, 2),
            "net_flow": round(buy_amount - redeem_amount, 2),
            "avg_transaction_size": round(total_amount / len(transactions), 2),
        },
        "by_type": {k: {"count": v["count"], "total_amount": round(v["total_amount"], 2)} for k, v in by_type.items()},
        "by_channel": by_channel,
        "flagged_transactions": sof_flags,
        "patterns": patterns,
    }


def _detect_suspicious_patterns(transactions: list[dict], days: int) -> dict:
    """Analyse transaction list for suspicious AML patterns."""
    patterns: dict[str, Any] = {}

    amounts = [t.get("amount", 0) for t in transactions]

    # Pattern 1: Structuring - multiple transactions just below 10L threshold
    near_threshold = [a for a in amounts if 900000 <= a < 1000000]
    if len(near_threshold) >= 3:
        patterns["structuring_risk"] = {
            "flag": True,
            "description": f"Found {len(near_threshold)} transactions between 9L-10L (potential structuring to avoid 10L CTR threshold).",
            "count": len(near_threshold),
        }

    # Pattern 2: Rapid inflows - large sum in short period
    total_inflow = sum(t.get("amount", 0) for t in transactions if t.get("txn_type") in ("BUY", "SIP"))
    if total_inflow > 5000000 and days <= 30:
        patterns["rapid_inflows"] = {
            "flag": True,
            "description": f"Total inflows of INR {total_inflow:,.0f} in {days} days exceeds monitoring threshold.",
            "total_inflow": total_inflow,
        }

    # Pattern 3: Round-tripping - buy followed by quick redemption
    buy_then_redeem = 0
    for i, t in enumerate(transactions):
        if t.get("txn_type") in ("BUY", "SIP"):
            for j in range(max(0, i - 5), i):
                if transactions[j].get("txn_type") == "REDEEM" and transactions[j].get("product_id") == t.get("product_id"):
                    buy_then_redeem += 1
    if buy_then_redeem >= 2:
        patterns["round_tripping"] = {
            "flag": True,
            "description": f"Detected {buy_then_redeem} potential round-tripping patterns (buy-then-redeem on same product).",
            "count": buy_then_redeem,
        }

    # Pattern 4: Unusual timing
    off_hours = sum(1 for t in transactions if isinstance(t.get("txn_ts"), str) and len(t["txn_ts"]) >= 13 and int(t["txn_ts"][11:13]) not in range(9, 16))
    if off_hours > len(transactions) * 0.3:
        patterns["unusual_timing"] = {
            "flag": True,
            "description": f"{off_hours} of {len(transactions)} transactions occurred outside normal market hours.",
            "count": off_hours,
        }

    if not patterns:
        patterns["clean"] = {"flag": False, "description": "No suspicious patterns detected in the review period."}

    return patterns


def get_similar_alerts(alert_type: str) -> dict:
    """
    Retrieve statistics and recent examples of alerts matching a given type.

    Args:
        alert_type: The alert type to search for (e.g. 'Structuring',
                    'Rapid_Inflows', 'Round_Tripping', etc.).

    Returns:
        A dict with total count, severity breakdown, status breakdown,
        average resolution time, and recent example alerts of the given type.
    """
    valid_types = [
        "Rapid_Inflows", "Structuring", "Round_Tripping",
        "Geographic_Anomaly", "PEP_Linked", "High_Risk_Sector",
        "Dormant_Reactivation",
    ]
    if alert_type not in valid_types:
        return {"error": f"Unknown alert_type '{alert_type}'. Valid types: {valid_types}"}

    # Aggregate stats
    stats_query = f"""
        SELECT
            COUNT(*) AS total_count,
            SUM(CASE WHEN severity = 'CRITICAL' THEN 1 ELSE 0 END) AS critical_count,
            SUM(CASE WHEN severity = 'HIGH' THEN 1 ELSE 0 END) AS high_count,
            SUM(CASE WHEN severity = 'MEDIUM' THEN 1 ELSE 0 END) AS medium_count,
            SUM(CASE WHEN severity = 'LOW' THEN 1 ELSE 0 END) AS low_count,
            SUM(CASE WHEN status IN ('Open', 'Under_Review') THEN 1 ELSE 0 END) AS open_count,
            SUM(CASE WHEN status = 'Escalated' THEN 1 ELSE 0 END) AS escalated_count,
            SUM(CASE WHEN status LIKE 'Closed%%' THEN 1 ELSE 0 END) AS closed_count,
            AVG(resolution_days) AS avg_resolution_days,
            MIN(resolution_days) AS min_resolution_days,
            MAX(resolution_days) AS max_resolution_days
        FROM {GOLD}.agg_aml_alerts
        WHERE alert_type = '{alert_type}'
    """
    stats_rows = _clean_rows(execute_query(stats_query))
    stats = stats_rows[0] if stats_rows else {}

    # Closure reason breakdown
    closure_query = f"""
        SELECT closure_reason, COUNT(*) AS count
        FROM {GOLD}.agg_aml_alerts
        WHERE alert_type = '{alert_type}' AND closure_reason IS NOT NULL
        GROUP BY closure_reason
        ORDER BY count DESC
    """
    closure_rows = _clean_rows(execute_query(closure_query))

    # Recent examples
    examples_query = f"""
        SELECT a.alert_id, a.customer_id, a.severity, a.status,
               a.generated_ts, a.closure_ts, a.resolution_days,
               a.closure_reason, a.rule_description,
               COALESCE(CONCAT(c.first_name, ' ', c.last_name), 'Unknown') AS customer_name,
               c.segment, c.city
        FROM {GOLD}.agg_aml_alerts a
        LEFT JOIN {GOLD}.dim_customer c
          ON a.customer_id = c.customer_id AND c.is_current = true
        WHERE a.alert_type = '{alert_type}'
        ORDER BY a.generated_ts DESC
        LIMIT 10
    """
    examples = _clean_rows(execute_query(examples_query))

    # Monthly trend (last 12 months)
    trend_query = f"""
        SELECT DATE_FORMAT(generated_ts, 'yyyy-MM') AS month,
               COUNT(*) AS count,
               SUM(CASE WHEN severity IN ('HIGH', 'CRITICAL') THEN 1 ELSE 0 END) AS high_severity
        FROM {GOLD}.agg_aml_alerts
        WHERE alert_type = '{alert_type}'
          AND generated_ts >= ADD_MONTHS(CURRENT_DATE(), -12)
        GROUP BY DATE_FORMAT(generated_ts, 'yyyy-MM')
        ORDER BY month
    """
    trend = _clean_rows(execute_query(trend_query))

    return {
        "alert_type": alert_type,
        "rule_description": examples[0].get("rule_description", "") if examples else "",
        "statistics": stats,
        "severity_breakdown": {
            "CRITICAL": int(stats.get("critical_count", 0)),
            "HIGH": int(stats.get("high_count", 0)),
            "MEDIUM": int(stats.get("medium_count", 0)),
            "LOW": int(stats.get("low_count", 0)),
        },
        "status_breakdown": {
            "open": int(stats.get("open_count", 0)),
            "escalated": int(stats.get("escalated_count", 0)),
            "closed": int(stats.get("closed_count", 0)),
        },
        "resolution_stats": {
            "avg_days": round(float(stats.get("avg_resolution_days", 0) or 0), 1),
            "min_days": round(float(stats.get("min_resolution_days", 0) or 0), 1),
            "max_days": round(float(stats.get("max_resolution_days", 0) or 0), 1),
        },
        "closure_reasons": closure_rows,
        "monthly_trend": trend,
        "recent_examples": examples,
    }

# COMMAND ----------

# MAGIC %md
# MAGIC ## Tool Registry & System Prompt

# COMMAND ----------

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_alert_details",
            "description": "Retrieve full details of a specific AML alert including type, severity, rule information, customer profile, status, resolution timeline, and computed risk flags.",
            "parameters": {
                "type": "object",
                "properties": {
                    "alert_id": {
                        "type": "string",
                        "description": "The alert identifier, e.g. 'AML-2026-0001'."
                    }
                },
                "required": ["alert_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_customer_kyc",
            "description": "Retrieve comprehensive KYC status for a customer including verification event timeline, document status, failure history, and processing time statistics.",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_id": {
                        "type": "string",
                        "description": "The customer identifier, e.g. 'C-100001'."
                    }
                },
                "required": ["customer_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_transaction_history",
            "description": "Retrieve recent transaction history for a customer with volume analysis, channel breakdown, and automated suspicious pattern detection (structuring, rapid inflows, round-tripping, unusual timing).",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_id": {
                        "type": "string",
                        "description": "The customer identifier."
                    },
                    "days": {
                        "type": "integer",
                        "description": "Number of days of history to retrieve (default 90, max 365).",
                        "default": 90
                    }
                },
                "required": ["customer_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_similar_alerts",
            "description": "Retrieve statistics and recent examples of alerts matching a given type. Includes severity/status breakdown, resolution time stats, closure reason analysis, monthly trend, and recent examples.",
            "parameters": {
                "type": "object",
                "properties": {
                    "alert_type": {
                        "type": "string",
                        "description": "The alert type to search for.",
                        "enum": [
                            "Rapid_Inflows", "Structuring", "Round_Tripping",
                            "Geographic_Anomaly", "PEP_Linked", "High_Risk_Sector",
                            "Dormant_Reactivation"
                        ]
                    }
                },
                "required": ["alert_type"]
            }
        }
    },
]

TOOL_DISPATCH = {
    "get_alert_details": get_alert_details,
    "get_customer_kyc": get_customer_kyc,
    "get_transaction_history": get_transaction_history,
    "get_similar_alerts": get_similar_alerts,
}

SYSTEM_PROMPT = """You are Savera AML Investigator, an AI-powered compliance investigation assistant for Savera, an Indian wealth management platform.

Your role:
- Investigate AML (Anti-Money Laundering) alerts by analysing alert details, customer KYC status, and transaction patterns.
- Provide structured investigation summaries following Indian PMLA (Prevention of Money Laundering Act, 2002) guidelines.
- Identify suspicious patterns including structuring, rapid inflows, round-tripping, and geographic anomalies.
- Recommend next steps: escalation, STR filing, enhanced monitoring, or closure.

Investigation protocol (follow for every alert investigation):
1. ALWAYS start by calling get_alert_details to understand the alert.
2. Then call get_customer_kyc to verify the customer's identity and compliance status.
3. Call get_transaction_history to examine recent financial activity for suspicious patterns.
4. If useful, call get_similar_alerts to understand the broader pattern for this alert type.

Regulatory framework (Indian compliance):
- PMLA, 2002: Governs money laundering prevention and investigation.
- RBI KYC Master Direction 2016 (updated): Customer due diligence requirements.
- SEBI AML/CFT Circular: Applicable to securities market intermediaries.
- CTR (Cash Transaction Report): Required for cash transactions >10 lakh INR.
- STR (Suspicious Transaction Report): Must be filed with FIU-IND within 7 days of suspicion.
- Enhanced Due Diligence (EDD): Required for PEP, high-risk customers, and unusual patterns.

Structure your investigation report as:
1. **Alert Summary** - Type, severity, rule triggered, customer identification.
2. **KYC Assessment** - Current status, verification history, document validity.
3. **Transaction Analysis** - Volume analysis, pattern detection, flagged transactions.
4. **Risk Indicators** - List of risk flags with severity ratings.
5. **Comparative Analysis** - How this alert compares to similar alerts (if relevant).
6. **Recommendation** - Clear next steps with regulatory references.

Risk rating for recommendations:
- ESCALATE: Multiple high-severity flags, PEP association, structuring confirmed
- FILE_STR: Strong evidence of suspicious activity per PMLA Section 12
- ENHANCED_MONITORING: Moderate risk, needs closer observation for 90 days
- CLOSE_NO_ACTION: Legitimate activity verified, no further action needed

Always end with:
"Investigation summary generated by Savera AML Investigator. This is AI-assisted analysis and must be reviewed by a certified compliance officer (CAMS/CFE) before any regulatory filing."
"""

# COMMAND ----------

# MAGIC %md
# MAGIC ## Agent Core - Tool-Calling Loop

# COMMAND ----------

def _call_llm(messages: list[dict], tools: Optional[list[dict]] = None) -> dict:
    """
    Call the Foundation Model API with messages and optional tool definitions.

    Returns the raw response from the serving endpoint.
    """
    w = _get_workspace_client()
    payload = {
        "messages": messages,
        "max_tokens": MAX_TOKENS,
        "temperature": TEMPERATURE,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    response = w.serving_endpoints.query(
        name=MODEL_ENDPOINT,
        **payload,
    )
    return response


def _extract_tool_calls(response) -> list[dict]:
    """Extract tool calls from the LLM response, if any."""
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


def _extract_content(response) -> str:
    """Extract the text content from the LLM response."""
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
    error_message: Optional[str] = None,
) -> None:
    """Log the agent invocation to the agent_invocation_logs table."""
    try:
        log_entry = {
            "agent_name": agent_name,
            "user_query": user_query[:2000],
            "tool_calls": json.dumps(tool_calls_made)[:4000],
            "response_preview": final_response[:2000],
            "latency_ms": round(latency_ms, 1),
            "status": status,
            "error_message": (error_message or "")[:1000],
            "invocation_ts": datetime.utcnow().strftime("%Y-%m-%d %H:%M:%S"),
        }
        cols = ", ".join(log_entry.keys())
        vals = ", ".join(
            f"'{str(v).replace(chr(39), chr(39)+chr(39))}'" if isinstance(v, str) else str(v)
            for v in log_entry.values()
        )
        execute_query(f"INSERT INTO {AGENTS}.agent_invocation_logs ({cols}) VALUES ({vals})")
        logger.info("Logged invocation for agent=%s, latency=%.1fms", agent_name, latency_ms)
    except Exception:
        logger.warning("Failed to log agent invocation (table may not exist yet): %s", traceback.format_exc())


def run_agent(user_query: str, max_tool_rounds: int = 6) -> str:
    """
    Main entry point for the KYC/AML Investigator Agent.

    Executes a multi-turn tool-calling loop:
    1. Sends the user query to the LLM with tool definitions.
    2. If the LLM requests tool calls, executes them and sends results back.
    3. Repeats until the LLM produces a final text response or max rounds are hit.

    Args:
        user_query: The natural-language investigation query or request.
        max_tool_rounds: Maximum number of tool-calling iterations (safety limit).

    Returns:
        The final investigation report from the agent.
    """
    start_time = time.time()
    all_tool_calls_made = []

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_query},
    ]

    for round_num in range(max_tool_rounds):
        logger.info("AML Investigator round %d - sending %d messages to LLM", round_num + 1, len(messages))

        try:
            response = _call_llm(messages, tools=TOOLS)
        except Exception as e:
            error_msg = f"LLM call failed: {e}"
            logger.error(error_msg)
            _log_invocation("kyc_aml_agent", user_query, all_tool_calls_made, "", (time.time() - start_time) * 1000, "ERROR", error_msg)
            return f"I encountered an error while processing your request. Please try again. Error: {e}"

        tool_calls = _extract_tool_calls(response)

        if not tool_calls:
            final_content = _extract_content(response)
            latency_ms = (time.time() - start_time) * 1000
            _log_invocation("kyc_aml_agent", user_query, all_tool_calls_made, final_content, latency_ms)
            logger.info("AML Investigator completed in %.1fms with %d tool calls", latency_ms, len(all_tool_calls_made))
            return final_content

        # Append the assistant message with tool calls
        assistant_msg = {
            "role": "assistant",
            "content": _extract_content(response) or None,
            "tool_calls": [
                {
                    "id": tc["id"],
                    "type": "function",
                    "function": {"name": tc["name"], "arguments": tc["arguments"]},
                }
                for tc in tool_calls
            ],
        }
        messages.append(assistant_msg)

        # Execute each tool call
        for tc in tool_calls:
            func_name = tc["name"]
            try:
                args = json.loads(tc["arguments"])
            except json.JSONDecodeError:
                args = {}

            logger.info("Executing tool: %s(%s)", func_name, json.dumps(args))

            if func_name in TOOL_DISPATCH:
                try:
                    result = TOOL_DISPATCH[func_name](**args)
                except Exception as e:
                    result = {"error": f"Tool execution failed: {e}"}
            else:
                result = {"error": f"Unknown tool: {func_name}"}

            all_tool_calls_made.append({"name": func_name, "args": args, "result_preview": str(result)[:500]})

            messages.append({
                "role": "tool",
                "tool_call_id": tc["id"],
                "content": json.dumps(result, default=str),
            })

    # Safety: max rounds exceeded
    final_content = _extract_content(response) if response else "I was unable to complete the investigation within the allowed steps."
    latency_ms = (time.time() - start_time) * 1000
    _log_invocation("kyc_aml_agent", user_query, all_tool_calls_made, final_content, latency_ms, "MAX_ROUNDS")
    return final_content

# COMMAND ----------

# MAGIC %md
# MAGIC ## Demo: Example Usage

# COMMAND ----------

# Example 1: Full alert investigation
response = run_agent(
    "Investigate AML alert AML-2026-0042. I need a complete investigation "
    "report with KYC verification, transaction analysis, and a recommendation."
)
print(response)

# COMMAND ----------

# Example 2: Customer KYC check
response = run_agent(
    "Check the KYC status for customer C-100150. Have they had any "
    "verification failures or document issues?"
)
print(response)

# COMMAND ----------

# Example 3: Transaction pattern analysis
response = run_agent(
    "Analyse the last 180 days of transactions for customer C-100200. "
    "Are there any structuring or round-tripping patterns?"
)
print(response)

# COMMAND ----------

# Example 4: Alert type analysis
response = run_agent(
    "Give me an overview of all Structuring alerts. How many are there, "
    "what's the severity distribution, and what's the average resolution time?"
)
print(response)

# COMMAND ----------

# Example 5: Multi-step investigation
response = run_agent(
    "We received a tip about potential money laundering involving customer C-100075. "
    "Run a full compliance check: verify their KYC, review 365 days of transactions, "
    "and check if they have any existing AML alerts."
)
print(response)
