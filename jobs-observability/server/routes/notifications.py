"""Notification configuration and sending endpoints."""

from fastapi import APIRouter, Query
from pydantic import BaseModel
from typing import Optional
from ..notifications import load_config, save_config, get_config_safe, send_email, build_alert_report_html
from ..db import execute_query

router = APIRouter()


class NotificationConfigInput(BaseModel):
    smtp_host: Optional[str] = None
    smtp_port: Optional[int] = None
    smtp_username: Optional[str] = None
    smtp_password: Optional[str] = None
    from_address: Optional[str] = None
    recipients: Optional[list[str]] = None
    enabled: Optional[bool] = None


@router.post("/notifications/configure")
def configure_notifications(config_input: NotificationConfigInput):
    """Save notification configuration."""
    current = load_config()
    update = config_input.model_dump(exclude_none=True)

    # Don't overwrite password with the masked value
    if update.get("smtp_password") == "********":
        del update["smtp_password"]

    current.update(update)
    save_config(current)
    return {"status": "ok"}


@router.get("/notifications/config")
def get_notification_config():
    """Get notification config (password masked)."""
    return get_config_safe()


@router.post("/notifications/test")
def send_test_email():
    """Send a test email to configured recipients."""
    config = load_config()
    recipients = config.get("recipients", [])
    if not recipients:
        return {"status": "error", "message": "No recipients configured"}

    try:
        send_email(
            subject="[Test] Jobs Observability Notification",
            html_body="""
            <html>
            <body style="margin:0;padding:20px;background:#0f1117;color:#e8eaf0;font-family:-apple-system,sans-serif;">
                <div style="max-width:500px;margin:0 auto;background:#1e2235;padding:24px;border-radius:12px;border:1px solid #2d3350;">
                    <h2 style="margin:0 0 12px;color:#ff6f00;">Test Notification</h2>
                    <p style="color:#8b90a5;">This is a test email from Jobs Observability. If you received this, email notifications are configured correctly.</p>
                </div>
            </body>
            </html>
            """,
            recipients=recipients,
        )
        return {"status": "ok", "message": f"Test email sent to {len(recipients)} recipients"}
    except Exception as e:
        return {"status": "error", "message": str(e)}


@router.post("/notifications/send-report")
def send_alert_report(days: int = Query(7, le=90)):
    """Generate current alerts and send an email report."""
    config = load_config()
    recipients = config.get("recipients", [])
    if not recipients:
        return {"status": "error", "message": "No recipients configured"}

    # Re-use the alerts query logic inline (lightweight version)
    spike_sql = f"""
    SELECT
        r.job_id,
        j.name AS job_name,
        j.creator_user_name AS owner,
        SUM(CASE WHEN r.period_start_time >= DATEADD(DAY, -{days}, CURRENT_TIMESTAMP()) AND r.result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1 ELSE 0 END) AS recent_failures,
        SUM(CASE WHEN r.period_start_time < DATEADD(DAY, -{days}, CURRENT_TIMESTAMP()) AND r.period_start_time >= DATEADD(DAY, -{days * 2}, CURRENT_TIMESTAMP()) AND r.result_state IN ('FAILED', 'TIMED_OUT', 'ERROR') THEN 1 ELSE 0 END) AS prior_failures
    FROM system.lakeflow.job_run_timeline r
    JOIN system.lakeflow.jobs j ON r.job_id = j.job_id
    WHERE r.period_start_time >= DATEADD(DAY, -{days * 2}, CURRENT_TIMESTAMP())
    GROUP BY r.job_id, j.name, j.creator_user_name
    HAVING recent_failures > 3 AND recent_failures > prior_failures * 1.5
    ORDER BY recent_failures DESC
    LIMIT 20
    """
    spikes = execute_query(spike_sql)

    alerts = []
    for s in spikes:
        alerts.append({
            "severity": "high",
            "job_name": s.get("job_name", "Unknown"),
            "owner": s.get("owner", ""),
            "message": f"{s.get('recent_failures', 0)} failures (was {s.get('prior_failures', 0)})",
        })

    if not alerts:
        return {"status": "ok", "message": "No alerts to report", "recipients": len(recipients)}

    try:
        html = build_alert_report_html(alerts)
        send_email(
            subject=f"[Jobs Observability] {len(alerts)} Alert(s) - Last {days} Days",
            html_body=html,
            recipients=recipients,
        )
        return {"status": "ok", "message": f"Report sent with {len(alerts)} alerts", "recipients": len(recipients)}
    except Exception as e:
        return {"status": "error", "message": str(e)}
