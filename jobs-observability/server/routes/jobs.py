"""Jobs inventory and detail endpoints."""

from fastapi import APIRouter, Query
from typing import Optional
from ..db import execute_query, executor

router = APIRouter()

VALID_STATUSES = {"SUCCEEDED", "FAILED", "ERROR", "TIMED_OUT", "CANCELLED", "RUNNING", "SKIPPED"}


@router.get("/jobs")
def list_jobs(
    owner: Optional[str] = Query(None),
    search: Optional[str] = Query(None),
    status: Optional[str] = Query(None),
    trigger_type: Optional[str] = Query(None),
    tag: Optional[str] = Query(None),
    limit: int = Query(100, le=500),
    offset: int = Query(0),
):
    """List all jobs/workflows with filters."""
    conditions = ["j.delete_time IS NULL"]
    if owner:
        conditions.append(f"j.creator_user_name = '{owner}'")
    if search:
        safe_search = search.replace("'", "''")
        conditions.append(f"LOWER(j.name) LIKE LOWER('%{safe_search}%')")
    if trigger_type:
        safe_trigger = trigger_type.replace("'", "''")
        conditions.append(f"j.trigger_type = '{safe_trigger}'")
    if tag:
        safe_tag = tag.replace("'", "''").lower()
        conditions.append(
            f"(EXISTS(FILTER(MAP_KEYS(j.tags), k -> LOWER(k) LIKE '%{safe_tag}%')) OR "
            f"EXISTS(FILTER(MAP_VALUES(j.tags), v -> LOWER(v) LIKE '%{safe_tag}%')))"
        )

    # Status filter requires a join with the latest run
    status_join = ""
    if status and status.upper() in VALID_STATUSES:
        safe_status = status.upper()
        status_join = f"""
        JOIN (
            SELECT job_id, result_state FROM (
                SELECT job_id, result_state,
                    ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY period_start_time DESC) AS rn
                FROM system.lakeflow.job_run_timeline
            ) WHERE rn = 1
        ) latest_run ON j.job_id = latest_run.job_id AND latest_run.result_state = '{safe_status}'
        """

    where_clause = " AND ".join(conditions)

    sql = f"""
    SELECT
        j.job_id,
        j.name,
        j.creator_user_name AS owner,
        j.description,
        j.trigger_type,
        j.tags,
        j.create_time,
        j.run_as_user_name
    FROM system.lakeflow.jobs j
    {status_join}
    WHERE {where_clause}
    ORDER BY j.name
    LIMIT {limit}
    OFFSET {offset}
    """

    count_sql = f"""
    SELECT COUNT(*) AS total
    FROM system.lakeflow.jobs j
    {status_join}
    WHERE {where_clause}
    """

    # Run list and count in parallel
    f_jobs = executor.submit(execute_query, sql)
    f_count = executor.submit(execute_query, count_sql)

    jobs = f_jobs.result()
    count_result = f_count.result()
    total = count_result[0]["total"] if count_result else 0

    # Get last run info for each job (depends on job list results)
    if jobs:
        job_ids = ",".join([f"'{j['job_id']}'" for j in jobs])
        runs_sql = f"""
        SELECT
            job_id,
            result_state AS last_status,
            period_end_time AS last_run_time,
            run_duration_seconds AS last_duration_sec
        FROM (
            SELECT *,
                ROW_NUMBER() OVER (PARTITION BY job_id ORDER BY period_start_time DESC) AS rn
            FROM system.lakeflow.job_run_timeline
            WHERE job_id IN ({job_ids})
        )
        WHERE rn = 1
        """
        last_runs = execute_query(runs_sql)
        run_map = {r["job_id"]: r for r in last_runs}

        for job in jobs:
            run_info = run_map.get(job["job_id"], {})
            job["last_status"] = run_info.get("last_status")
            job["last_run_time"] = str(run_info.get("last_run_time", ""))
            job["last_duration_sec"] = run_info.get("last_duration_sec")

    return {"jobs": jobs, "total": total, "limit": limit, "offset": offset}


@router.get("/jobs/owners/list")
def list_owners():
    """List all unique job owners."""
    sql = """
    SELECT DISTINCT creator_user_name AS owner
    FROM system.lakeflow.jobs
    WHERE creator_user_name IS NOT NULL
      AND delete_time IS NULL
    ORDER BY owner
    LIMIT 200
    """
    return execute_query(sql)


@router.get("/jobs/trigger-types/list")
def list_trigger_types():
    """List all distinct trigger types."""
    sql = """
    SELECT DISTINCT trigger_type
    FROM system.lakeflow.jobs
    WHERE trigger_type IS NOT NULL
      AND delete_time IS NULL
    ORDER BY trigger_type
    LIMIT 50
    """
    results = execute_query(sql)
    return [r["trigger_type"] for r in results if r.get("trigger_type")]


@router.get("/jobs/{job_id}")
def get_job_detail(job_id: str):
    """Get detailed info for a single job."""
    sql = f"""
    SELECT
        job_id,
        name,
        creator_user_name AS owner,
        description,
        trigger_type,
        tags,
        create_time,
        run_as_user_name
    FROM system.lakeflow.jobs
    WHERE job_id = '{job_id}'
    """
    results = execute_query(sql)
    if not results:
        return {"error": "Job not found"}
    return results[0]


@router.get("/jobs/{job_id}/runs")
def get_job_runs(
    job_id: str,
    days: int = Query(7, le=90),
    limit: int = Query(50, le=200),
):
    """Get run history and metrics for a job."""
    sql = f"""
    SELECT
        run_id,
        result_state,
        period_start_time AS start_time,
        period_end_time AS end_time,
        run_duration_seconds AS duration_sec,
        run_type,
        error_message
    FROM system.lakeflow.job_run_timeline
    WHERE job_id = '{job_id}'
      AND period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP())
    ORDER BY period_start_time DESC
    LIMIT {limit}
    """
    runs = execute_query(sql)

    # Compute metrics
    metrics_sql = f"""
    SELECT
        COUNT(*) AS total_runs,
        SUM(CASE WHEN result_state = 'SUCCEEDED' THEN 1 ELSE 0 END) AS successes,
        SUM(CASE WHEN result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1 ELSE 0 END) AS failures,
        SUM(CASE WHEN result_state = 'CANCELLED' THEN 1 ELSE 0 END) AS canceled,
        AVG(run_duration_seconds) AS avg_duration_sec,
        PERCENTILE_CONT(0.5) WITHIN GROUP (ORDER BY run_duration_seconds) AS p50_duration_sec,
        PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY run_duration_seconds) AS p90_duration_sec,
        PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY run_duration_seconds) AS p99_duration_sec
    FROM system.lakeflow.job_run_timeline
    WHERE job_id = '{job_id}'
      AND period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP())
      AND period_end_time IS NOT NULL
      AND run_duration_seconds IS NOT NULL
    """
    metrics = execute_query(metrics_sql)
    m = metrics[0] if metrics else {}

    total = m.get("total_runs", 0) or 0
    successes = m.get("successes", 0) or 0
    success_rate = round(successes / total * 100, 2) if total > 0 else 0

    return {
        "runs": runs,
        "metrics": {
            "total_runs": total,
            "successes": successes,
            "failures": m.get("failures", 0),
            "canceled": m.get("canceled", 0),
            "success_rate": success_rate,
            "avg_duration_sec": round(float(m.get("avg_duration_sec") or 0), 1),
            "p50_duration_sec": round(float(m.get("p50_duration_sec") or 0), 1),
            "p90_duration_sec": round(float(m.get("p90_duration_sec") or 0), 1),
            "p99_duration_sec": round(float(m.get("p99_duration_sec") or 0), 1),
        },
        "days": days,
    }


@router.get("/jobs/{job_id}/runs/{run_id}/tasks")
def get_run_tasks(job_id: str, run_id: str):
    """Get task-level breakdown for a multi-task workflow run."""
    sql = f"""
    SELECT
        task_key,
        result_state,
        period_start_time AS start_time,
        period_end_time AS end_time,
        execution_duration_seconds AS duration_sec,
        error_message
    FROM system.lakeflow.job_task_run_timeline
    WHERE job_id = '{job_id}'
      AND job_run_id = '{run_id}'
    ORDER BY period_start_time
    """
    tasks = execute_query(sql)
    return {"tasks": tasks, "job_id": job_id, "run_id": run_id}


@router.get("/jobs/{job_id}/recommendations")
def get_job_recommendations(job_id: str, days: int = Query(30, le=90)):
    """Get recommendations based on failure patterns and duration trends."""
    # Top recurring error patterns
    errors_sql = f"""
    SELECT
        error_message,
        COUNT(*) AS occurrences,
        MAX(period_start_time) AS last_seen
    FROM system.lakeflow.job_run_timeline
    WHERE job_id = '{job_id}'
      AND result_state IN ('FAILED', 'TIMED_OUT', 'ERROR')
      AND error_message IS NOT NULL
      AND period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP())
    GROUP BY error_message
    ORDER BY occurrences DESC
    LIMIT 5
    """

    # Duration trend: compare recent half vs older half
    duration_sql = f"""
    SELECT
        AVG(CASE WHEN period_start_time >= DATEADD(DAY, -{days // 2}, CURRENT_TIMESTAMP()) THEN run_duration_seconds END) AS recent_avg,
        AVG(CASE WHEN period_start_time < DATEADD(DAY, -{days // 2}, CURRENT_TIMESTAMP()) THEN run_duration_seconds END) AS older_avg
    FROM system.lakeflow.job_run_timeline
    WHERE job_id = '{job_id}'
      AND period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP())
      AND run_duration_seconds IS NOT NULL
      AND period_end_time IS NOT NULL
    """

    f_errors = executor.submit(execute_query, errors_sql)
    f_duration = executor.submit(execute_query, duration_sql)

    error_patterns = f_errors.result()
    duration_result = f_duration.result()

    recommendations = []
    failure_patterns = []

    # Process error patterns
    for ep in error_patterns:
        msg = str(ep.get("error_message", ""))
        count = ep.get("occurrences", 0)
        failure_patterns.append({
            "error_message": msg[:300],
            "occurrences": count,
            "last_seen": str(ep.get("last_seen", "")),
        })

        # Generate recommendation from top error
        if len(recommendations) == 0:
            lower = msg.lower()
            if any(kw in lower for kw in ['out of memory', 'oom', 'java.lang.outofmemoryerror']):
                recommendations.append({
                    "type": "memory",
                    "priority": "high",
                    "title": "Memory pressure detected",
                    "detail": f"Seen {count} times. The job is running out of memory.",
                    "action": "Increase driver/executor memory or reduce data partition sizes.",
                })
            elif any(kw in lower for kw in ['permission', 'access denied', 'unauthorized']):
                recommendations.append({
                    "type": "permissions",
                    "priority": "high",
                    "title": "Permission issues",
                    "detail": f"Seen {count} times. Access is being denied.",
                    "action": "Check ACLs and grants for the run-as user on all referenced resources.",
                })
            elif any(kw in lower for kw in ['not found', 'does not exist', 'no such']):
                recommendations.append({
                    "type": "missing_resource",
                    "priority": "high",
                    "title": "Missing resource references",
                    "detail": f"Seen {count} times. A table, path, or resource cannot be found.",
                    "action": "Verify upstream dependencies exist. Check for renames or deletions.",
                })
            else:
                snippet = msg[:120].replace('\n', ' ')
                recommendations.append({
                    "type": "error_pattern",
                    "priority": "medium",
                    "title": "Recurring error pattern",
                    "detail": f"Seen {count} times: {snippet}",
                    "action": "Investigate and fix the root cause of this recurring error.",
                })

    # Process duration trend
    if duration_result:
        d = duration_result[0]
        recent = float(d.get("recent_avg") or 0)
        older = float(d.get("older_avg") or 0)
        if older > 0 and recent > older * 1.3:
            pct = round((recent - older) / older * 100, 0)
            recommendations.append({
                "type": "duration_trend",
                "priority": "medium",
                "title": "Duration is trending up",
                "detail": f"Average duration increased {pct}% from {round(older)}s to {round(recent)}s.",
                "action": "Check for data volume growth, cluster sizing, or code changes.",
            })

    return {
        "recommendations": recommendations,
        "failure_patterns": failure_patterns,
    }
