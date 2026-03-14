"""Alerts and recommendations endpoint."""

from fastapi import APIRouter, Query
from pydantic import BaseModel
from ..db import execute_query, executor
from ..llm import generate_alert_recommendations

router = APIRouter()


class AlertInput(BaseModel):
    job_name: str
    type: str
    severity: str
    message: str
    error_snippet: str | None = None


class RecommendationRequest(BaseModel):
    alerts: list[AlertInput]


@router.post("/alerts/recommendations")
def get_llm_recommendations(req: RecommendationRequest):
    """Generate LLM-powered recommendations for a list of alerts."""
    alerts_dicts = [a.model_dump() for a in req.alerts]
    recs = generate_alert_recommendations(alerts_dicts)
    return {"recommendations": {str(k): v for k, v in recs.items()}}


def _generate_recommendation(job_name: str, error_text: str | None) -> str:
    """Generate a smart recommendation based on error message patterns."""
    if not error_text:
        return f"Investigate recent changes to job '{job_name}'. Check error logs for common failure patterns."

    lower = error_text.lower()

    if any(kw in lower for kw in ['out of memory', 'oom', 'java.lang.outofmemoryerror', 'memory exceeded']):
        return f"Job '{job_name}' is hitting memory limits. Consider increasing driver/executor memory, reducing partition sizes, or optimizing data shuffles."

    if any(kw in lower for kw in ['permission', 'access denied', 'unauthorized', 'forbidden', 'acl']):
        return f"Job '{job_name}' has permission issues. Verify that the run-as user has correct ACLs on all referenced tables, volumes, and clusters."

    if any(kw in lower for kw in ['timeout', 'timed out', 'deadline exceeded', 'connection timed out']):
        return f"Job '{job_name}' is timing out. Consider scaling up compute, increasing timeout thresholds, or breaking the job into smaller tasks."

    if any(kw in lower for kw in ['not found', 'no such', 'does not exist', 'table not found', 'path does not exist']):
        return f"Job '{job_name}' references missing resources. Check for upstream table/path renames, deleted objects, or catalog changes."

    if any(kw in lower for kw in ['schema mismatch', 'type mismatch', 'cannot cast', 'incompatible types']):
        return f"Job '{job_name}' has schema issues. Check for upstream schema changes and update the job's column references or casting logic."

    if any(kw in lower for kw in ['connection refused', 'connection reset', 'network', 'dns']):
        return f"Job '{job_name}' has connectivity issues. Verify network configuration, firewall rules, and endpoint availability."

    # Fallback: include the error snippet
    snippet = error_text[:150].replace('\n', ' ')
    return f"Recent error for '{job_name}': {snippet}. Investigate the root cause and consider adding retries or alerts."


@router.get("/alerts")
def get_alerts(days: int = Query(7, le=90)):
    """Generate alerts and recommendations based on job metrics."""

    # 1. Failure spikes
    spike_sql = f"""
    SELECT
        r.job_id,
        j.name,
        j.creator_user_name AS owner,
        SUM(CASE WHEN r.period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP()) AND r.result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1 ELSE 0 END) AS recent_failures,
        SUM(CASE WHEN r.period_start_time < DATEADD(DAY, -{days}, CURRENT_TIMESTAMP()) AND r.period_start_time >= DATEADD(DAY, -{days * 2}, CURRENT_TIMESTAMP()) AND r.result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1 ELSE 0 END) AS prior_failures
    FROM system.lakeflow.job_run_timeline r
    JOIN system.lakeflow.jobs j ON r.job_id = j.job_id
    WHERE r.period_start_time >= DATEADD(DAY, -{days * 2}, CURRENT_TIMESTAMP())
    GROUP BY r.job_id, j.name, j.creator_user_name
    HAVING recent_failures > 3 AND recent_failures > prior_failures * 1.5
    ORDER BY recent_failures DESC
    LIMIT 10
    """

    # 2. Duration increases
    duration_sql = f"""
    SELECT
        r.job_id,
        j.name,
        j.creator_user_name AS owner,
        AVG(CASE WHEN r.period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP()) THEN r.run_duration_seconds END) AS recent_avg_sec,
        AVG(CASE WHEN r.period_start_time < DATEADD(DAY, -{days}, CURRENT_TIMESTAMP()) AND r.period_start_time >= DATEADD(DAY, -{days * 2}, CURRENT_TIMESTAMP()) THEN r.run_duration_seconds END) AS prior_avg_sec
    FROM system.lakeflow.job_run_timeline r
    JOIN system.lakeflow.jobs j ON r.job_id = j.job_id
    WHERE r.period_start_time >= DATEADD(DAY, -{days * 2}, CURRENT_TIMESTAMP())
      AND r.period_end_time IS NOT NULL
      AND r.run_duration_seconds IS NOT NULL
    GROUP BY r.job_id, j.name, j.creator_user_name
    HAVING recent_avg_sec > 60 AND prior_avg_sec > 0 AND recent_avg_sec > prior_avg_sec * 1.4
    ORDER BY (recent_avg_sec - prior_avg_sec) DESC
    LIMIT 10
    """

    # 3. Cost growth
    cost_sql = f"""
    SELECT
        u.usage_metadata.job_id AS job_id,
        j.name,
        j.creator_user_name AS owner,
        SUM(CASE WHEN u.usage_date >= DATEADD(DAY, -{days}, CURRENT_DATE()) THEN u.usage_quantity ELSE 0 END) AS recent_dbus,
        SUM(CASE WHEN u.usage_date < DATEADD(DAY, -{days}, CURRENT_DATE()) AND u.usage_date >= DATEADD(DAY, -{days * 2}, CURRENT_DATE()) THEN u.usage_quantity ELSE 0 END) AS prior_dbus
    FROM system.billing.usage u
    LEFT JOIN system.lakeflow.jobs j ON u.usage_metadata.job_id = j.job_id
    WHERE u.usage_date >= DATEADD(DAY, -{days * 2}, CURRENT_DATE())
      AND u.usage_metadata.job_id IS NOT NULL
    GROUP BY u.usage_metadata.job_id, j.name, j.creator_user_name
    HAVING recent_dbus > 100 AND prior_dbus > 0 AND recent_dbus > prior_dbus * 1.5
    ORDER BY (recent_dbus - prior_dbus) DESC
    LIMIT 10
    """

    # 4. Frequent manual reruns
    rerun_sql = f"""
    SELECT
        r.job_id,
        j.name,
        j.creator_user_name AS owner,
        SUM(CASE WHEN r.run_type = 'SUBMIT_RUN' THEN 1 ELSE 0 END) AS manual_runs,
        COUNT(*) AS total_runs
    FROM system.lakeflow.job_run_timeline r
    JOIN system.lakeflow.jobs j ON r.job_id = j.job_id
    WHERE r.period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP())
    GROUP BY r.job_id, j.name, j.creator_user_name
    HAVING manual_runs > 5 AND manual_runs > total_runs * 0.3
    ORDER BY manual_runs DESC
    LIMIT 10
    """

    # Run all 4 queries in parallel
    f_spikes = executor.submit(execute_query, spike_sql)
    f_durations = executor.submit(execute_query, duration_sql)
    f_costs = executor.submit(execute_query, cost_sql)
    f_reruns = executor.submit(execute_query, rerun_sql)

    spikes = f_spikes.result()
    durations = f_durations.result()
    costs = f_costs.result()
    reruns = f_reruns.result()

    # Fetch error messages for failing jobs (failure spike jobs)
    error_map: dict[str, str] = {}
    if spikes:
        spike_job_ids = ",".join([f"'{s['job_id']}'" for s in spikes])
        error_sql = f"""
        SELECT job_id, error_message FROM (
            SELECT job_id, error_message,
                ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY period_start_time DESC) AS rn
            FROM system.lakeflow.job_run_timeline
            WHERE job_id IN ({spike_job_ids})
              AND result_state IN ('FAILED', 'TIMED_OUT', 'ERROR')
              AND period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP())
        )
        WHERE rn = 1
        """
        try:
            error_results = execute_query(error_sql)
            for e in error_results:
                msg = e.get("error_message")
                if msg:
                    error_map[str(e["job_id"])] = str(msg)
        except Exception:
            pass  # Graceful fallback if error_message column is unavailable

    alerts = []

    for s in spikes:
        job_id_str = str(s["job_id"])
        error_text = error_map.get(job_id_str)
        error_snippet = error_text[:200] if error_text else None
        alerts.append({
            "type": "failure_spike",
            "severity": "high",
            "job_id": s["job_id"],
            "job_name": s["name"],
            "owner": s["owner"],
            "message": f"Failure spike detected: {s['recent_failures']} failures in the last {days} days (vs {s['prior_failures']} in the prior period).",
            "recommendation": _generate_recommendation(s["name"], error_text),
            "error_snippet": error_snippet,
        })

    for d in durations:
        recent = round(float(d.get("recent_avg_sec") or 0), 0)
        prior = round(float(d.get("prior_avg_sec") or 0), 0)
        pct = round((recent - prior) / prior * 100, 0) if prior > 0 else 0
        alerts.append({
            "type": "duration_increase",
            "severity": "medium",
            "job_id": d["job_id"],
            "job_name": d["name"],
            "owner": d["owner"],
            "message": f"Duration increased {pct}%: avg {recent}s (was {prior}s).",
            "recommendation": f"Consider scaling up compute for job '{d['name']}' or investigating data volume changes.",
            "error_snippet": None,
        })

    for c in costs:
        recent = round(float(c.get("recent_dbus") or 0), 1)
        prior = round(float(c.get("prior_dbus") or 0), 1)
        pct = round((recent - prior) / prior * 100, 0) if prior > 0 else 0
        alerts.append({
            "type": "cost_growth",
            "severity": "medium",
            "job_id": c["job_id"],
            "job_name": c["name"],
            "owner": c["owner"],
            "message": f"Cost grew {pct}%: {recent} DBUs (was {prior} DBUs).",
            "recommendation": f"Review cluster sizing and data volumes for job '{c['name']}'. Consider using photon or spot instances.",
            "error_snippet": None,
        })

    for r in reruns:
        alerts.append({
            "type": "frequent_reruns",
            "severity": "low",
            "job_id": r["job_id"],
            "job_name": r["name"],
            "owner": r["owner"],
            "message": f"{r['manual_runs']} manual reruns out of {r['total_runs']} total runs.",
            "recommendation": f"Job '{r['name']}' has frequent manual reruns. Investigate root failures and consider adding retries or fixing underlying issues.",
            "error_snippet": None,
        })

    severity_order = {"high": 0, "medium": 1, "low": 2}
    alerts.sort(key=lambda x: severity_order.get(x["severity"], 3))

    return {"alerts": alerts, "total": len(alerts), "days": days}
