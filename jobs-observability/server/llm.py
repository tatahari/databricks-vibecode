"""LLM client for generating AI-powered alert recommendations."""

import hashlib
import json
import os
import threading
import time

from openai import OpenAI

from .config import get_workspace_host, get_token

# Lazy singleton client
_client = None
_client_lock = threading.Lock()

# LLM response cache: { hash -> (timestamp, result) }
_llm_cache: dict[str, tuple[float, dict]] = {}
_llm_cache_lock = threading.Lock()
_LLM_CACHE_TTL = 600  # 10 minutes


def _get_client() -> OpenAI:
    global _client
    with _client_lock:
        if _client is None:
            host = get_workspace_host()
            token = get_token()
            _client = OpenAI(api_key=token, base_url=f"{host}/serving-endpoints")
    return _client


def invalidate_llm_cache():
    """Clear all cached LLM results."""
    with _llm_cache_lock:
        _llm_cache.clear()


def generate_alert_recommendations(alerts: list[dict]) -> dict[int, str]:
    """Send all alerts to LLM in one batch call, return {index: recommendation}."""
    if not alerts:
        return {}

    # Cache key based on alert content
    cache_key = hashlib.md5(json.dumps(alerts, sort_keys=True).encode()).hexdigest()
    with _llm_cache_lock:
        if cache_key in _llm_cache:
            ts, result = _llm_cache[cache_key]
            if time.time() - ts < _LLM_CACHE_TTL:
                return result

    # Build prompt with all alerts
    alert_descriptions = []
    for i, a in enumerate(alerts):
        desc = f"Alert {i}: job='{a.get('job_name', '')}', type={a.get('type', '')}, "
        desc += f"severity={a.get('severity', '')}, message='{a.get('message', '')}'"
        if a.get("error_snippet"):
            desc += f", error='{a['error_snippet']}'"
        alert_descriptions.append(desc)

    prompt = (
        "You are a Databricks platform expert. For each alert below, provide a specific, "
        "actionable recommendation to resolve it. Consider the error context, job name, and alert type.\n\n"
        + "\n".join(alert_descriptions)
        + "\n\nRespond with a JSON object where keys are the alert indices (as strings) and values are "
        "recommendation strings (2-3 sentences each). Be specific about Databricks features, "
        'configurations, and best practices. Example: {"0": "recommendation for alert 0", "1": "..."}\n\n'
        "Return ONLY the JSON object, no markdown fences or extra text."
    )

    model = os.environ.get("LLM_MODEL_NAME", "databricks-claude-sonnet-4-5")
    try:
        client = _get_client()
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            max_tokens=4096,
            temperature=0.3,
        )
        content = response.choices[0].message.content.strip()
        # Handle potential markdown fences in response
        if content.startswith("```"):
            content = content.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        result = {int(k): v for k, v in json.loads(content).items()}
    except Exception as e:
        print(f"LLM recommendation error: {e}")
        return {}

    with _llm_cache_lock:
        _llm_cache[cache_key] = (time.time(), result)
    return result
