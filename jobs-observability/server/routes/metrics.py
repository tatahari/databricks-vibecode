"""Aggregate metrics and dashboard endpoints."""

from fastapi import APIRouter, Query
from ..db import execute_query, executor

router = APIRouter()


@router.get("/metrics/overview")
def get_overview(days: int = Query(7, le=90)):
    """Get aggregate dashboard metrics."""
    stats_sql = f"""
    SELECT
        COUNT(DISTINCT job_id) AS total_jobs,
        COUNT(*) AS total_runs,
        SUM(CASE WHEN result_state = 'SUCCEEDED' THEN 1 ELSE 0 END) AS successes,
        SUM(CASE WHEN result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1 ELSE 0 END) AS failures,
        SUM(CASE WHEN result_state = 'CANCELLED' THEN 1 ELSE 0 END) AS canceled
    FROM system.lakeflow.job_run_timeline
    WHERE period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP())
    """

    trend_sql = f"""
    SELECT
        DATE(period_start_time) AS date,
        SUM(CASE WHEN result_state = 'SUCCEEDED' THEN 1 ELSE 0 END) AS successes,
        SUM(CASE WHEN result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1 ELSE 0 END) AS failures,
        COUNT(*) AS total
    FROM system.lakeflow.job_run_timeline
    WHERE period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP())
    GROUP BY DATE(period_start_time)
    ORDER BY date
    """

    top_failures_sql = f"""
    SELECT
        r.job_id,
        j.name,
        j.creator_user_name AS owner,
        SUM(CASE WHEN r.result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1 ELSE 0 END) AS failure_count,
        ROUND(SUM(CASE WHEN r.result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1.0 ELSE 0 END) / COUNT(*) * 100, 1) AS failure_pct
    FROM system.lakeflow.job_run_timeline r
    JOIN system.lakeflow.jobs j ON r.job_id = j.job_id
    WHERE r.period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP())
    GROUP BY r.job_id, j.name, j.creator_user_name
    HAVING SUM(CASE WHEN r.result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1 ELSE 0 END) > 0
    ORDER BY failure_count DESC
    LIMIT 10
    """

    heatmap_sql = f"""
    SELECT
        DAYOFWEEK(period_start_time) AS day_of_week,
        HOUR(period_start_time) AS hour_of_day,
        SUM(CASE WHEN result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1 ELSE 0 END) AS failures,
        COUNT(*) AS total_runs
    FROM system.lakeflow.job_run_timeline
    WHERE period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP())
    GROUP BY DAYOFWEEK(period_start_time), HOUR(period_start_time)
    ORDER BY day_of_week, hour_of_day
    """

    # Run all 4 queries in parallel
    f_stats = executor.submit(execute_query, stats_sql)
    f_trend = executor.submit(execute_query, trend_sql)
    f_failures = executor.submit(execute_query, top_failures_sql)
    f_heatmap = executor.submit(execute_query, heatmap_sql)

    stats = f_stats.result()
    trend = f_trend.result()
    top_failures = f_failures.result()
    heatmap = f_heatmap.result()

    s = stats[0] if stats else {}
    total_runs = s.get("total_runs", 0) or 0
    successes = s.get("successes", 0) or 0
    overall_success_rate = round(successes / total_runs * 100, 2) if total_runs > 0 else 0

    return {
        "summary": {
            "total_jobs": s.get("total_jobs", 0),
            "total_runs": total_runs,
            "successes": successes,
            "failures": s.get("failures", 0),
            "canceled": s.get("canceled", 0),
            "success_rate": overall_success_rate,
        },
        "trend": trend,
        "top_failures": top_failures,
        "heatmap": heatmap,
        "days": days,
    }


# --- Split overview sub-endpoints for progressive frontend loading ---

@router.get("/metrics/overview/summary")
def get_overview_summary(days: int = Query(7, le=90)):
    """Just the stat card aggregates (fastest query)."""
    stats_sql = f"""
    SELECT
        COUNT(DISTINCT job_id) AS total_jobs,
        COUNT(*) AS total_runs,
        SUM(CASE WHEN result_state = 'SUCCEEDED' THEN 1 ELSE 0 END) AS successes,
        SUM(CASE WHEN result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1 ELSE 0 END) AS failures,
        SUM(CASE WHEN result_state = 'CANCELLED' THEN 1 ELSE 0 END) AS canceled
    FROM system.lakeflow.job_run_timeline
    WHERE period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP())
    """
    stats = execute_query(stats_sql)
    s = stats[0] if stats else {}
    total_runs = s.get("total_runs", 0) or 0
    successes = s.get("successes", 0) or 0
    overall_success_rate = round(successes / total_runs * 100, 2) if total_runs > 0 else 0

    return {
        "total_jobs": s.get("total_jobs", 0),
        "total_runs": total_runs,
        "successes": successes,
        "failures": s.get("failures", 0),
        "canceled": s.get("canceled", 0),
        "success_rate": overall_success_rate,
    }


@router.get("/metrics/overview/trend")
def get_overview_trend(days: int = Query(7, le=90)):
    """Daily success/failure trend."""
    trend_sql = f"""
    SELECT
        DATE(period_start_time) AS date,
        SUM(CASE WHEN result_state = 'SUCCEEDED' THEN 1 ELSE 0 END) AS successes,
        SUM(CASE WHEN result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1 ELSE 0 END) AS failures,
        COUNT(*) AS total
    FROM system.lakeflow.job_run_timeline
    WHERE period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP())
    GROUP BY DATE(period_start_time)
    ORDER BY date
    """
    return execute_query(trend_sql)


@router.get("/metrics/overview/top-failures")
def get_overview_top_failures(days: int = Query(7, le=90)):
    """Top 10 failing jobs."""
    top_failures_sql = f"""
    SELECT
        r.job_id,
        j.name,
        j.creator_user_name AS owner,
        SUM(CASE WHEN r.result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1 ELSE 0 END) AS failure_count,
        ROUND(SUM(CASE WHEN r.result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1.0 ELSE 0 END) / COUNT(*) * 100, 1) AS failure_pct
    FROM system.lakeflow.job_run_timeline r
    JOIN system.lakeflow.jobs j ON r.job_id = j.job_id
    WHERE r.period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP())
    GROUP BY r.job_id, j.name, j.creator_user_name
    HAVING SUM(CASE WHEN r.result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1 ELSE 0 END) > 0
    ORDER BY failure_count DESC
    LIMIT 10
    """
    return execute_query(top_failures_sql)


@router.get("/metrics/overview/heatmap")
def get_overview_heatmap(days: int = Query(7, le=90)):
    """Hour/day failure heatmap data."""
    heatmap_sql = f"""
    SELECT
        DAYOFWEEK(period_start_time) AS day_of_week,
        HOUR(period_start_time) AS hour_of_day,
        SUM(CASE WHEN result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1 ELSE 0 END) AS failures,
        COUNT(*) AS total_runs
    FROM system.lakeflow.job_run_timeline
    WHERE period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP())
    GROUP BY DAYOFWEEK(period_start_time), HOUR(period_start_time)
    ORDER BY day_of_week, hour_of_day
    """
    return execute_query(heatmap_sql)


@router.get("/metrics/cost")
def get_cost_metrics(days: int = Query(7, le=90)):
    """Get cost and resource metrics."""
    cost_sql = f"""
    SELECT
        usage_metadata.job_id AS job_id,
        j.name AS job_name,
        j.creator_user_name AS owner,
        SUM(usage_quantity) AS total_dbus,
        ROUND(SUM(usage_quantity) * 0.07, 2) AS estimated_cost_usd,
        COUNT(DISTINCT usage_date) AS active_days
    FROM system.billing.usage u
    LEFT JOIN system.lakeflow.jobs j ON u.usage_metadata.job_id = j.job_id
    WHERE u.usage_date >= DATEADD(DAY, -{days}, CURRENT_DATE())
      AND u.usage_metadata.job_id IS NOT NULL
    GROUP BY usage_metadata.job_id, j.name, j.creator_user_name
    ORDER BY total_dbus DESC
    LIMIT 20
    """

    cost_trend_sql = f"""
    SELECT
        usage_date AS date,
        SUM(usage_quantity) AS total_dbus,
        ROUND(SUM(usage_quantity) * 0.07, 2) AS estimated_cost_usd
    FROM system.billing.usage
    WHERE usage_date >= DATEADD(DAY, -{days}, CURRENT_DATE())
      AND usage_metadata.job_id IS NOT NULL
    GROUP BY usage_date
    ORDER BY date
    """

    # Run both queries in parallel
    f_cost = executor.submit(execute_query, cost_sql)
    f_trend = executor.submit(execute_query, cost_trend_sql)

    top_cost = f_cost.result()
    cost_trend = f_trend.result()

    # Derive totals and peaks from cost_trend instead of separate queries
    total_dbus = sum(float(row.get("total_dbus") or 0) for row in cost_trend)
    total_cost_usd = round(total_dbus * 0.07, 2)
    peaks = sorted(cost_trend, key=lambda r: float(r.get("total_dbus") or 0), reverse=True)[:10]

    return {
        "summary": {
            "total_dbus": round(total_dbus, 2),
            "total_cost_usd": total_cost_usd,
        },
        "top_cost_jobs": top_cost,
        "cost_trend": cost_trend,
        "compute_peaks": peaks,
        "days": days,
    }


@router.get("/metrics/reliability")
def get_reliability(days: int = Query(30, le=90)):
    """Get reliability metrics and SLO compliance."""
    sql = f"""
    SELECT
        r.job_id,
        j.name,
        j.creator_user_name AS owner,
        COUNT(*) AS total_runs,
        SUM(CASE WHEN r.result_state = 'SUCCEEDED' THEN 1 ELSE 0 END) AS successes,
        ROUND(SUM(CASE WHEN r.result_state = 'SUCCEEDED' THEN 1.0 ELSE 0 END) / NULLIF(COUNT(*), 0) * 100, 2) AS success_rate,
        ROUND(AVG(r.run_duration_seconds), 1) AS avg_duration_sec,
        ROUND(PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY r.run_duration_seconds), 1) AS p90_duration_sec
    FROM system.lakeflow.job_run_timeline r
    JOIN system.lakeflow.jobs j ON r.job_id = j.job_id
    WHERE r.period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP())
      AND r.period_end_time IS NOT NULL
      AND r.run_duration_seconds IS NOT NULL
    GROUP BY r.job_id, j.name, j.creator_user_name
    HAVING COUNT(*) >= 5
    ORDER BY success_rate ASC
    LIMIT 50
    """

    wow_sql = """
    SELECT
        r.job_id,
        j.name,
        SUM(CASE WHEN r.period_start_time >= DATEADD(DAY, -7, CURRENT_TIMESTAMP()) AND r.result_state = 'SUCCEEDED' THEN 1.0 ELSE 0 END) /
            NULLIF(SUM(CASE WHEN r.period_start_time >= DATEADD(DAY, -7, CURRENT_TIMESTAMP()) THEN 1 ELSE 0 END), 0) * 100 AS this_week_rate,
        SUM(CASE WHEN r.period_start_time < DATEADD(DAY, -7, CURRENT_TIMESTAMP()) AND r.period_start_time >= DATEADD(DAY, -14, CURRENT_TIMESTAMP()) AND r.result_state = 'SUCCEEDED' THEN 1.0 ELSE 0 END) /
            NULLIF(SUM(CASE WHEN r.period_start_time < DATEADD(DAY, -7, CURRENT_TIMESTAMP()) AND r.period_start_time >= DATEADD(DAY, -14, CURRENT_TIMESTAMP()) THEN 1 ELSE 0 END), 0) * 100 AS last_week_rate
    FROM system.lakeflow.job_run_timeline r
    JOIN system.lakeflow.jobs j ON r.job_id = j.job_id
    WHERE r.period_start_time >= DATEADD(DAY, -14, CURRENT_TIMESTAMP())
    GROUP BY r.job_id, j.name
    HAVING SUM(CASE WHEN r.period_start_time >= DATEADD(DAY, -7, CURRENT_TIMESTAMP()) THEN 1 ELSE 0 END) >= 3
    """

    # Run both queries in parallel
    f_reliability = executor.submit(execute_query, sql)
    f_wow = executor.submit(execute_query, wow_sql)

    reliability = f_reliability.result()
    wow = f_wow.result()

    at_risk = []
    for w in wow:
        tw = float(w.get("this_week_rate") or 0)
        lw = float(w.get("last_week_rate") or 100)
        if lw > 0 and tw < lw - 10:
            at_risk.append({
                "job_id": w["job_id"],
                "name": w["name"],
                "this_week_rate": round(tw, 2),
                "last_week_rate": round(lw, 2),
                "degradation": round(lw - tw, 2),
            })
    at_risk.sort(key=lambda x: x["degradation"], reverse=True)

    return {
        "reliability": reliability,
        "at_risk": at_risk[:10],
        "days": days,
    }
