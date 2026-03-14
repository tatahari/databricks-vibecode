"""SLO definition and compliance endpoints."""

from fastapi import APIRouter
from pydantic import BaseModel
from typing import Optional
from ..db import execute_query

router = APIRouter()

# In-memory SLO store (in production, use Lakebase)
_slos: dict[str, dict] = {}


class SLODefinition(BaseModel):
    job_id: str
    success_rate_target: Optional[float] = None
    p90_duration_target_sec: Optional[float] = None
    window_days: int = 30


@router.post("/slos")
def create_slo(slo: SLODefinition):
    """Define an SLO for a job."""
    _slos[slo.job_id] = slo.model_dump()
    return {"status": "created", "slo": _slos[slo.job_id]}


@router.get("/slos")
def list_slos():
    """List all defined SLOs with compliance status."""
    results = []
    for job_id, slo in _slos.items():
        window = slo["window_days"]
        sql = f"""
        SELECT
            j.name,
            COUNT(*) AS total_runs,
            ROUND(SUM(CASE WHEN r.result_state = 'SUCCEEDED' THEN 1.0 ELSE 0 END) / NULLIF(COUNT(*), 0) * 100, 2) AS success_rate,
            ROUND(PERCENTILE_CONT(0.9) WITHIN GROUP (ORDER BY r.run_duration_seconds), 1) AS p90_duration_sec
        FROM system.lakeflow.job_run_timeline r
        JOIN system.lakeflow.jobs j ON r.job_id = j.job_id
        WHERE r.job_id = '{job_id}'
          AND r.period_start_time >= DATEADD(DAY, -{window}, CURRENT_TIMESTAMP())
          AND r.period_end_time IS NOT NULL
          AND r.run_duration_seconds IS NOT NULL
        GROUP BY j.name
        """
        metrics = execute_query(sql)
        m = metrics[0] if metrics else {}

        current_rate = float(m.get("success_rate") or 0)
        current_p90 = float(m.get("p90_duration_sec") or 0)

        sr_target = slo.get("success_rate_target")
        p90_target = slo.get("p90_duration_target_sec")

        sr_pass = current_rate >= sr_target if sr_target else None
        p90_pass = current_p90 <= p90_target if p90_target else None

        overall_pass = all(
            x for x in [sr_pass, p90_pass] if x is not None
        ) if any(x is not None for x in [sr_pass, p90_pass]) else None

        results.append({
            "job_id": job_id,
            "job_name": m.get("name", f"Job {job_id}"),
            "slo": slo,
            "current": {
                "success_rate": current_rate,
                "p90_duration_sec": current_p90,
                "total_runs": m.get("total_runs", 0),
            },
            "compliance": {
                "success_rate_pass": sr_pass,
                "p90_duration_pass": p90_pass,
                "overall_pass": overall_pass,
            },
        })

    return {"slos": results}


@router.delete("/slos/{job_id}")
def delete_slo(job_id: str):
    """Delete an SLO."""
    if job_id in _slos:
        del _slos[job_id]
        return {"status": "deleted"}
    return {"error": "SLO not found"}
