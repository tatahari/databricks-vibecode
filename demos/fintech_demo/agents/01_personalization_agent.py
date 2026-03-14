# Databricks notebook source
# MAGIC %md
# MAGIC # Savera Personalization Agent
# MAGIC
# MAGIC **Purpose:** Recommend next-best-actions for wealth management customers using
# MAGIC Databricks Foundation Model APIs and the Agent Framework tool-calling pattern.
# MAGIC
# MAGIC The agent queries churn scores, next-best-action predictions, customer profiles,
# MAGIC and portfolio data from Unity Catalog tables, then synthesises a personalised
# MAGIC recommendation using Meta Llama 3.3 70B via the Foundation Model API.
# MAGIC
# MAGIC **Tables used:**
# MAGIC | Layer | Table |
# MAGIC |-------|-------|
# MAGIC | Gold  | `dim_customer`, `fact_transactions`, `fact_holdings_snapshot` |
# MAGIC | ML    | `churn_scores`, `next_best_action` |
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
logger = logging.getLogger("personalization_agent")

# COMMAND ----------

# MAGIC %md
# MAGIC ## Configuration

# COMMAND ----------

CATALOG = os.environ.get("CATALOG", "sree_lakebase_catalog")
GOLD = f"{CATALOG}.savera_gold"
ML = f"{CATALOG}.savera_ml"
AGENTS = f"{CATALOG}.savera_agents"
WAREHOUSE_ID = os.environ.get("DATABRICKS_WAREHOUSE_ID", "d70afe7625a1508e")

MODEL_ENDPOINT = "databricks-meta-llama-3-3-70b-instruct"
MAX_TOKENS = 2048
TEMPERATURE = 0.3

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

def get_customer_profile(customer_id: str) -> dict:
    """
    Retrieve the full customer profile from dim_customer.

    Args:
        customer_id: The customer identifier (e.g. 'C-100001').

    Returns:
        A dict with customer demographics, segment, risk profile, and onboarding info.
        Returns an error dict if the customer is not found.
    """
    query = f"""
        SELECT customer_id, first_name, last_name, gender, age,
               city, state, city_tier, occupation, income_band,
               risk_profile, risk_score, segment, onboarding_date,
               kyc_status, is_active, referral_source
        FROM {GOLD}.dim_customer
        WHERE customer_id = '{customer_id}' AND is_current = true
        LIMIT 1
    """
    rows = _clean_rows(execute_query(query))
    if not rows:
        return {"error": f"Customer {customer_id} not found."}
    return rows[0]


def get_churn_risk(customer_id: str) -> dict:
    """
    Retrieve the latest churn risk score and contributing factors for a customer.

    Args:
        customer_id: The customer identifier.

    Returns:
        A dict with churn_probability, risk_band, top_risk_factor,
        days_since_last_txn, and sip_adherence_rate.
    """
    query = f"""
        SELECT customer_id, churn_probability, churn_risk_band,
               top_risk_factor, days_since_last_txn, sip_adherence_rate
        FROM {ML}.churn_scores
        WHERE customer_id = '{customer_id}'
          AND score_date = (SELECT MAX(score_date) FROM {ML}.churn_scores)
        LIMIT 1
    """
    rows = _clean_rows(execute_query(query))
    if not rows:
        return {"error": f"No churn score found for {customer_id}."}
    return rows[0]


def get_recommendations(customer_id: str) -> dict:
    """
    Retrieve the next-best-action recommendation from the ML model output.

    Args:
        customer_id: The customer identifier.

    Returns:
        A dict with recommended_action, confidence, action_detail,
        and expected_impact_inr.
    """
    query = f"""
        SELECT customer_id, recommended_action, confidence,
               action_detail, expected_impact_inr
        FROM {ML}.next_best_action
        WHERE customer_id = '{customer_id}'
          AND score_date = (SELECT MAX(score_date) FROM {ML}.next_best_action)
        LIMIT 1
    """
    rows = _clean_rows(execute_query(query))
    if not rows:
        return {"error": f"No recommendation found for {customer_id}."}
    return rows[0]


def get_portfolio_summary(customer_id: str) -> dict:
    """
    Compute a portfolio summary from the latest holdings snapshot.

    Args:
        customer_id: The customer identifier.

    Returns:
        A dict with total_value, total_pnl, product_type breakdown,
        top holdings, and recent transaction count.
    """
    holdings_query = f"""
        SELECT product_type, product_id, units, avg_cost, market_value,
               unrealized_pnl, unrealized_pnl_pct, sector
        FROM {GOLD}.fact_holdings_snapshot
        WHERE customer_id = '{customer_id}'
          AND snapshot_date = (
              SELECT MAX(snapshot_date)
              FROM {GOLD}.fact_holdings_snapshot
              WHERE customer_id = '{customer_id}'
          )
        ORDER BY market_value DESC
    """
    holdings = _clean_rows(execute_query(holdings_query))
    if not holdings:
        return {"error": f"No holdings found for {customer_id}."}

    total_value = sum(h.get("market_value", 0) for h in holdings)
    total_pnl = sum(h.get("unrealized_pnl", 0) for h in holdings)

    # Breakdown by product type
    by_type: dict[str, float] = {}
    for h in holdings:
        pt = h.get("product_type", "Other")
        by_type[pt] = by_type.get(pt, 0) + h.get("market_value", 0)

    allocation = {
        pt: {"value": round(val, 2), "pct": round(val / total_value * 100, 1) if total_value else 0}
        for pt, val in by_type.items()
    }

    # Sector breakdown
    by_sector: dict[str, float] = {}
    for h in holdings:
        s = h.get("sector", "Other")
        by_sector[s] = by_sector.get(s, 0) + h.get("market_value", 0)
    top_sectors = sorted(by_sector.items(), key=lambda x: x[1], reverse=True)[:5]

    # Recent transactions
    txn_query = f"""
        SELECT COUNT(*) AS txn_count, SUM(amount) AS total_amount
        FROM {GOLD}.fact_transactions
        WHERE customer_id = '{customer_id}'
          AND txn_ts >= DATE_ADD(CURRENT_DATE(), -90)
    """
    txn_rows = _clean_rows(execute_query(txn_query))
    recent_txn = txn_rows[0] if txn_rows else {"txn_count": 0, "total_amount": 0}

    return {
        "total_portfolio_value": round(total_value, 2),
        "total_unrealized_pnl": round(total_pnl, 2),
        "overall_return_pct": round(total_pnl / (total_value - total_pnl) * 100, 2) if (total_value - total_pnl) > 0 else 0,
        "num_holdings": len(holdings),
        "allocation_by_type": allocation,
        "top_sectors": [{"sector": s, "value": round(v, 2)} for s, v in top_sectors],
        "top_5_holdings": holdings[:5],
        "recent_90d_transactions": int(recent_txn.get("txn_count", 0)),
        "recent_90d_amount": round(float(recent_txn.get("total_amount", 0) or 0), 2),
    }

# COMMAND ----------

# MAGIC %md
# MAGIC ## Tool Registry & System Prompt

# COMMAND ----------

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_customer_profile",
            "description": "Retrieve the full customer profile including demographics, segment, risk profile, KYC status, and onboarding information.",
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
            "name": "get_churn_risk",
            "description": "Retrieve the latest churn risk score, risk band, top contributing factor, days since last transaction, and SIP adherence rate for a customer.",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_id": {
                        "type": "string",
                        "description": "The customer identifier."
                    }
                },
                "required": ["customer_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_recommendations",
            "description": "Retrieve the ML-generated next-best-action recommendation including the action type, confidence score, detail, and expected financial impact.",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_id": {
                        "type": "string",
                        "description": "The customer identifier."
                    }
                },
                "required": ["customer_id"]
            }
        }
    },
    {
        "type": "function",
        "function": {
            "name": "get_portfolio_summary",
            "description": "Compute a portfolio summary from the latest holdings snapshot including total value, P&L, allocation by product type, top sectors, top holdings, and recent transaction activity.",
            "parameters": {
                "type": "object",
                "properties": {
                    "customer_id": {
                        "type": "string",
                        "description": "The customer identifier."
                    }
                },
                "required": ["customer_id"]
            }
        }
    },
]

TOOL_DISPATCH = {
    "get_customer_profile": get_customer_profile,
    "get_churn_risk": get_churn_risk,
    "get_recommendations": get_recommendations,
    "get_portfolio_summary": get_portfolio_summary,
}

SYSTEM_PROMPT = """You are Savera Wealth Advisor, an AI-powered personalisation agent for Savera, a leading Indian wealth management platform.

Your role:
- Analyse customer profiles, churn risk scores, portfolio holdings, and ML-generated recommendations.
- Provide personalised, actionable next-best-action advice tailored to the customer's risk profile, segment, and financial goals.
- Be proactive: if a customer is at high churn risk, recommend retention actions. If portfolio is unbalanced, suggest rebalancing.
- Always ground your advice in the data from the tools. Never fabricate numbers.

Guidelines:
1. When asked about a customer, ALWAYS call get_customer_profile first to understand their context.
2. Then call get_churn_risk and get_recommendations for ML-driven insights.
3. Call get_portfolio_summary if the question involves investments, returns, or portfolio-level advice.
4. Present amounts in INR with proper formatting (lakhs/crores for large amounts).
5. Be SEBI-compliant: include disclaimers that this is AI-generated advice and not a substitute for a certified advisor.
6. Structure your response with clear sections: Customer Overview, Risk Assessment, Portfolio Snapshot, Recommendations.
7. Prioritise actionable advice over generic commentary.

Disclaimer to include in every response:
"This is AI-generated guidance based on data models. Please consult your Savera relationship manager or a SEBI-registered advisor before taking action."
"""

# COMMAND ----------

# MAGIC %md
# MAGIC ## Agent Core - Tool-Calling Loop

# COMMAND ----------

def _call_llm(messages: list[dict], tools: Optional[list[dict]] = None) -> dict:
    """
    Call the Foundation Model API with messages and optional tool definitions.

    Returns the raw response dict from the serving endpoint.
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
    Main entry point for the Personalization Agent.

    Executes a multi-turn tool-calling loop:
    1. Sends the user query to the LLM with tool definitions.
    2. If the LLM requests tool calls, executes them and sends results back.
    3. Repeats until the LLM produces a final text response or max rounds are hit.

    Args:
        user_query: The natural-language question or request from the user.
        max_tool_rounds: Maximum number of tool-calling iterations (safety limit).

    Returns:
        The final text response from the agent.
    """
    start_time = time.time()
    all_tool_calls_made = []

    messages = [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": user_query},
    ]

    for round_num in range(max_tool_rounds):
        logger.info("Agent round %d - sending %d messages to LLM", round_num + 1, len(messages))

        try:
            response = _call_llm(messages, tools=TOOLS)
        except Exception as e:
            error_msg = f"LLM call failed: {e}"
            logger.error(error_msg)
            _log_invocation("personalization_agent", user_query, all_tool_calls_made, "", (time.time() - start_time) * 1000, "ERROR", error_msg)
            return f"I encountered an error while processing your request. Please try again. Error: {e}"

        tool_calls = _extract_tool_calls(response)

        if not tool_calls:
            # No tool calls means the LLM has produced a final answer
            final_content = _extract_content(response)
            latency_ms = (time.time() - start_time) * 1000
            _log_invocation("personalization_agent", user_query, all_tool_calls_made, final_content, latency_ms)
            logger.info("Agent completed in %.1fms with %d tool calls", latency_ms, len(all_tool_calls_made))
            return final_content

        # Append the assistant message with tool calls to the conversation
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
    final_content = _extract_content(response) if response else "I was unable to complete the analysis within the allowed steps."
    latency_ms = (time.time() - start_time) * 1000
    _log_invocation("personalization_agent", user_query, all_tool_calls_made, final_content, latency_ms, "MAX_ROUNDS")
    return final_content

# COMMAND ----------

# MAGIC %md
# MAGIC ## Demo: Example Usage

# COMMAND ----------

# Example 1: Personalised advice for a specific customer
response = run_agent(
    "I'd like a full personalised review for customer C-100042. "
    "What's their churn risk, and what should we recommend to retain them?"
)
print(response)

# COMMAND ----------

# Example 2: Portfolio-focused question
response = run_agent(
    "Show me the portfolio summary for customer C-100100 and suggest "
    "any rebalancing actions based on their risk profile."
)
print(response)

# COMMAND ----------

# Example 3: Quick churn risk check
response = run_agent(
    "What is the churn risk for customer C-100250? Just give me the key numbers."
)
print(response)
