# Databricks notebook source
# MAGIC %md
# MAGIC # Savera Risk Copilot Agent
# MAGIC
# MAGIC **Purpose:** Analyse portfolio risk, check limit breaches, explain VaR metrics,
# MAGIC and provide SEBI-compliant risk commentary using Databricks Foundation Model APIs.
# MAGIC
# MAGIC The agent queries aggregated risk metrics and limit breach data from Unity Catalog,
# MAGIC then uses Meta Llama 3.3 70B to produce structured risk analysis and explanations.
# MAGIC
# MAGIC **Tables used:**
# MAGIC | Layer | Table |
# MAGIC |-------|-------|
# MAGIC | Gold  | `agg_risk_metrics` |
# MAGIC | Bronze | `raw_risk_limits` |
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
logger = logging.getLogger("risk_copilot")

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

def get_risk_metrics(dimension_type: str) -> dict:
    """
    Retrieve aggregated risk metrics for a given dimension type.

    Args:
        dimension_type: One of 'Sector', 'Product_Type', or 'Asset_Class'.
                        Controls the grouping dimension for VaR, volatility,
                        and exposure metrics.

    Returns:
        A dict with 'dimension_type', 'calc_date', and a list of 'metrics'
        containing VaR (95/99), volatility, max drawdown, HHI, and exposure
        for each dimension value.
    """
    valid_dimensions = ("Sector", "Product_Type", "Asset_Class")
    if dimension_type not in valid_dimensions:
        return {"error": f"Invalid dimension_type '{dimension_type}'. Must be one of: {valid_dimensions}"}

    query = f"""
        SELECT dimension_type, dimension_value, calc_date,
               var_95_1d, var_99_1d, volatility_30d,
               max_drawdown_1y, concentration_hhi, total_exposure_crore
        FROM {GOLD}.agg_risk_metrics
        WHERE dimension_type = '{dimension_type}'
          AND calc_date = (SELECT MAX(calc_date) FROM {GOLD}.agg_risk_metrics)
        ORDER BY total_exposure_crore DESC
    """
    rows = _clean_rows(execute_query(query))
    if not rows:
        return {"error": f"No risk metrics found for dimension_type='{dimension_type}'."}

    total_exposure = sum(r.get("total_exposure_crore", 0) for r in rows)
    avg_var_99 = sum(r.get("var_99_1d", 0) for r in rows) / len(rows) if rows else 0
    avg_volatility = sum(r.get("volatility_30d", 0) for r in rows) / len(rows) if rows else 0

    return {
        "dimension_type": dimension_type,
        "calc_date": rows[0].get("calc_date", ""),
        "summary": {
            "total_exposure_crore": round(total_exposure, 2),
            "avg_var_99_1d": round(avg_var_99, 2),
            "avg_volatility_30d": round(avg_volatility, 4),
            "num_dimensions": len(rows),
        },
        "metrics": rows,
    }


def get_limit_breaches() -> dict:
    """
    Retrieve all current risk limit breaches and warnings.

    Returns:
        A dict containing 'breach_count', 'warning_count', and a list of
        'breaches' with details including limit_id, dimension, metric,
        threshold, current value, and breach level.
    """
    query = f"""
        SELECT limit_id, dimension_type, dimension_value, metric,
               limit_threshold, warning_threshold, current_value,
               breach_level, last_checked_ts
        FROM {BRONZE}.raw_risk_limits
        WHERE breach_level != 'OK'
        ORDER BY
            CASE breach_level
                WHEN 'BREACH' THEN 1
                WHEN 'WARNING' THEN 2
                ELSE 3
            END,
            last_checked_ts DESC
    """
    rows = _clean_rows(execute_query(query))

    breach_count = sum(1 for r in rows if r.get("breach_level") == "BREACH")
    warning_count = sum(1 for r in rows if r.get("breach_level") == "WARNING")

    # Enrich each row with breach percentage
    enriched = []
    for r in rows:
        threshold = r.get("limit_threshold", 0)
        current = r.get("current_value", 0)
        breach_pct = round((current - threshold) / threshold * 100, 1) if threshold else 0
        enriched.append({
            **r,
            "breach_pct": breach_pct,
            "severity_label": "CRITICAL" if breach_pct > 10 else ("HIGH" if breach_pct > 0 else "WATCH"),
        })

    return {
        "total_exceptions": len(rows),
        "breach_count": breach_count,
        "warning_count": warning_count,
        "last_check": rows[0].get("last_checked_ts", "") if rows else "",
        "breaches": enriched,
    }


def get_sector_exposure() -> dict:
    """
    Retrieve sector-level exposure and concentration analysis.

    Returns:
        A dict with total portfolio exposure, a list of sectors with their
        exposure values and portfolio weights, and a concentration risk flag
        if any sector exceeds 25% of the total.
    """
    query = f"""
        SELECT dimension_value AS sector,
               total_exposure_crore,
               var_99_1d,
               volatility_30d,
               concentration_hhi
        FROM {GOLD}.agg_risk_metrics
        WHERE dimension_type = 'Sector'
          AND calc_date = (SELECT MAX(calc_date) FROM {GOLD}.agg_risk_metrics WHERE dimension_type = 'Sector')
        ORDER BY total_exposure_crore DESC
    """
    rows = _clean_rows(execute_query(query))
    if not rows:
        return {"error": "No sector exposure data found."}

    total_exposure = sum(r.get("total_exposure_crore", 0) for r in rows)

    sectors = []
    concentration_warnings = []
    for r in rows:
        exposure = r.get("total_exposure_crore", 0)
        weight_pct = round(exposure / total_exposure * 100, 1) if total_exposure else 0
        sectors.append({
            "sector": r["sector"],
            "exposure_crore": round(exposure, 2),
            "weight_pct": weight_pct,
            "var_99_1d": r.get("var_99_1d", 0),
            "volatility_30d": r.get("volatility_30d", 0),
            "hhi": r.get("concentration_hhi", 0),
        })
        if weight_pct > 25:
            concentration_warnings.append(f"{r['sector']} at {weight_pct}% exceeds 25% SEBI single-sector limit")

    return {
        "total_portfolio_exposure_crore": round(total_exposure, 2),
        "num_sectors": len(sectors),
        "sectors": sectors,
        "concentration_warnings": concentration_warnings,
        "hhi_portfolio": round(sum((s["weight_pct"] / 100) ** 2 for s in sectors), 4),
    }


def explain_var(confidence_level: float) -> dict:
    """
    Explain Value-at-Risk for the portfolio at a given confidence level.

    Fetches current VaR numbers and provides context for interpretation.

    Args:
        confidence_level: The VaR confidence level, typically 0.95 or 0.99.

    Returns:
        A dict with the VaR metric name, portfolio-level aggregated VaR,
        breakdown by dimension, and an interpretive explanation.
    """
    if confidence_level not in (0.95, 0.99):
        return {"error": f"Unsupported confidence level {confidence_level}. Use 0.95 or 0.99."}

    var_col = "var_95_1d" if confidence_level == 0.95 else "var_99_1d"
    conf_label = "95%" if confidence_level == 0.95 else "99%"

    query = f"""
        SELECT dimension_type, dimension_value, {var_col} AS var_value,
               total_exposure_crore, volatility_30d
        FROM {GOLD}.agg_risk_metrics
        WHERE calc_date = (SELECT MAX(calc_date) FROM {GOLD}.agg_risk_metrics)
        ORDER BY {var_col} DESC
    """
    rows = _clean_rows(execute_query(query))
    if not rows:
        return {"error": "No VaR data available."}

    total_var = sum(r.get("var_value", 0) for r in rows)
    total_exposure = sum(r.get("total_exposure_crore", 0) for r in rows)

    # Group by dimension_type
    by_type: dict[str, list] = {}
    for r in rows:
        dt = r.get("dimension_type", "Other")
        by_type.setdefault(dt, []).append(r)

    breakdown = {}
    for dt, items in by_type.items():
        breakdown[dt] = [
            {
                "dimension_value": r["dimension_value"],
                "var_value": r.get("var_value", 0),
                "exposure_crore": r.get("total_exposure_crore", 0),
                "volatility_30d": r.get("volatility_30d", 0),
            }
            for r in items
        ]

    return {
        "confidence_level": conf_label,
        "metric": f"VaR {conf_label} (1-day)",
        "portfolio_var_total": round(total_var, 2),
        "portfolio_exposure_crore": round(total_exposure, 2),
        "var_as_pct_of_exposure": round(total_var / total_exposure * 100, 4) if total_exposure else 0,
        "interpretation": (
            f"With {conf_label} confidence, the portfolio could lose up to "
            f"INR {total_var:,.2f} crore in a single trading day. "
            f"This represents {round(total_var / total_exposure * 100, 2)}% "
            f"of total exposure ({total_exposure:,.2f} crore)."
        ),
        "breakdown_by_dimension": breakdown,
    }

# COMMAND ----------

# MAGIC %md
# MAGIC ## Tool Registry & System Prompt

# COMMAND ----------

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_risk_metrics",
            "description": "Retrieve aggregated risk metrics (VaR 95/99, volatility, drawdown, HHI, exposure) for a given dimension type. Use 'Sector' for sector-level view, 'Product_Type' for product-level, or 'Asset_Class' for asset class breakdown.",
            "parameters": {
                "type": "object",
                "properties": {
                    "dimension_type": {
                        "type": "string",
                        "description": "The grouping dimension. One of: 'Sector', 'Product_Type', 'Asset_Class'.",
                        "enum": ["Sector", "Product_Type", "Asset_Class"]
                    }
                },
                "required": ["dimension_type"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_limit_breaches",
            "description": "Retrieve all current risk limit breaches and warnings across sectors and product types. Returns breach count, warning count, and detailed breach information including percentage over limit.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_sector_exposure",
            "description": "Retrieve sector-level exposure breakdown with portfolio weights, VaR, volatility, and concentration risk flags. Identifies sectors exceeding the 25% SEBI single-sector limit.",
            "parameters": {
                "type": "object",
                "properties": {},
                "required": []
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "explain_var",
            "description": "Explain the Value-at-Risk metric at a given confidence level (0.95 or 0.99) with portfolio-level aggregation, breakdown by dimension, and plain-English interpretation.",
            "parameters": {
                "type": "object",
                "properties": {
                    "confidence_level": {
                        "type": "number",
                        "description": "The VaR confidence level. Must be 0.95 or 0.99.",
                        "enum": [0.95, 0.99]
                    }
                },
                "required": ["confidence_level"]
            }
        }
    },
]

TOOL_DISPATCH = {
    "get_risk_metrics": get_risk_metrics,
    "get_limit_breaches": get_limit_breaches,
    "get_sector_exposure": get_sector_exposure,
    "explain_var": explain_var,
}

SYSTEM_PROMPT = """You are Savera Risk Copilot, an AI-powered risk analysis assistant for Savera, an Indian wealth management platform regulated by SEBI.

Your role:
- Analyse portfolio risk metrics including Value-at-Risk (VaR), volatility, drawdown, and concentration.
- Identify and explain risk limit breaches and warnings.
- Provide sector exposure analysis with SEBI-compliant concentration checks.
- Explain complex risk concepts (VaR, HHI, drawdown) in clear business terms for portfolio managers and CXOs.

Guidelines:
1. Always use tools to fetch live data before answering. Never fabricate metrics.
2. When discussing VaR, always specify the confidence level and time horizon (1-day).
3. Flag any SEBI regulatory concerns: single-sector concentration >25%, limit breaches, etc.
4. Present data in structured tables where appropriate.
5. Use INR crore as the standard unit for exposure and VaR values.
6. For volatility and drawdown, use percentage format.
7. Provide both the numbers AND actionable risk mitigation recommendations.
8. Compare metrics against thresholds: VaR as % of AUM, concentration vs SEBI limits.

Risk severity classification:
- CRITICAL: Active breaches exceeding limit by >10%, or VaR >5% of total exposure
- HIGH: Active breaches <=10% over limit, or VaR 3-5% of exposure
- MEDIUM: Warnings approaching limits, or elevated volatility
- LOW: All within limits, normal market conditions

Always end with:
"Risk analysis generated by Savera Risk Copilot. All metrics are based on model outputs and historical data. Consult the risk management team for final decisions."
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


def run_agent(user_query: str, max_tool_rounds: int = 5) -> str:
    """
    Main entry point for the Risk Copilot Agent.

    Executes a multi-turn tool-calling loop:
    1. Sends the user query to the LLM with tool definitions.
    2. If the LLM requests tool calls, executes them and sends results back.
    3. Repeats until the LLM produces a final text response or max rounds are hit.

    Args:
        user_query: The natural-language risk analysis question or request.
        max_tool_rounds: Maximum number of tool-calling iterations (safety limit).

    Returns:
        The final text response from the risk copilot.
    """
    start_time = time.time()
    all_tool_calls_made = []

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_query},
    ]

    for round_num in range(max_tool_rounds):
        logger.info("Risk Copilot round %d - sending %d messages to LLM", round_num + 1, len(messages))

        try:
            response = _call_llm(messages, tools=TOOLS)
        except Exception as e:
            error_msg = f"LLM call failed: {e}"
            logger.error(error_msg)
            _log_invocation("risk_copilot", user_query, all_tool_calls_made, "", (time.time() - start_time) * 1000, "ERROR", error_msg)
            return f"I encountered an error while processing your request. Please try again. Error: {e}"

        tool_calls = _extract_tool_calls(response)

        if not tool_calls:
            final_content = _extract_content(response)
            latency_ms = (time.time() - start_time) * 1000
            _log_invocation("risk_copilot", user_query, all_tool_calls_made, final_content, latency_ms)
            logger.info("Risk Copilot completed in %.1fms with %d tool calls", latency_ms, len(all_tool_calls_made))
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
    final_content = _extract_content(response) if response else "I was unable to complete the risk analysis within the allowed steps."
    latency_ms = (time.time() - start_time) * 1000
    _log_invocation("risk_copilot", user_query, all_tool_calls_made, final_content, latency_ms, "MAX_ROUNDS")
    return final_content

# COMMAND ----------

# MAGIC %md
# MAGIC ## Demo: Example Usage

# COMMAND ----------

# Example 1: Comprehensive risk overview
response = run_agent(
    "Give me a complete risk overview of the portfolio. "
    "I want to see VaR at 99% confidence, any active limit breaches, "
    "and sector concentration analysis."
)
print(response)

# COMMAND ----------

# Example 2: Explain VaR to a non-technical stakeholder
response = run_agent(
    "Our CRO wants a simple explanation of our current VaR at 99% confidence. "
    "Explain what it means in plain English and whether we should be concerned."
)
print(response)

# COMMAND ----------

# Example 3: Limit breach investigation
response = run_agent(
    "Are there any active limit breaches? Which ones are the most critical "
    "and what remedial actions should we take?"
)
print(response)

# COMMAND ----------

# Example 4: Sector-specific deep dive
response = run_agent(
    "Show me the sector exposure breakdown. Is any sector exceeding "
    "SEBI concentration limits? What is the overall HHI?"
)
print(response)
