"""Email notification module using Python stdlib SMTP."""

import json
import os
import smtplib
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText

_CONFIG_PATH = os.path.join(os.path.dirname(__file__), "..", ".notification_config.json")


def load_config() -> dict:
    """Load notification config from disk."""
    if os.path.exists(_CONFIG_PATH):
        with open(_CONFIG_PATH, "r") as f:
            return json.load(f)
    return {
        "smtp_host": "",
        "smtp_port": 587,
        "smtp_username": "",
        "smtp_password": "",
        "from_address": "",
        "recipients": [],
        "enabled": False,
    }


def save_config(config: dict) -> None:
    """Save notification config to disk."""
    with open(_CONFIG_PATH, "w") as f:
        json.dump(config, f, indent=2)


def get_config_safe() -> dict:
    """Return config with password masked."""
    config = load_config()
    if config.get("smtp_password"):
        config["smtp_password"] = "********"
    return config


def send_email(subject: str, html_body: str, recipients: list[str]) -> None:
    """Send an HTML email via SMTP with STARTTLS."""
    config = load_config()
    if not config.get("smtp_host") or not recipients:
        raise ValueError("SMTP not configured or no recipients specified")

    msg = MIMEMultipart("alternative")
    msg["Subject"] = subject
    msg["From"] = config.get("from_address") or config["smtp_username"]
    msg["To"] = ", ".join(recipients)
    msg.attach(MIMEText(html_body, "html"))

    with smtplib.SMTP(config["smtp_host"], config.get("smtp_port", 587)) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        if config.get("smtp_username") and config.get("smtp_password"):
            server.login(config["smtp_username"], config["smtp_password"])
        server.sendmail(msg["From"], recipients, msg.as_string())


def build_alert_report_html(alerts: list[dict]) -> str:
    """Build a dark-themed HTML email with alert summary."""
    high = sum(1 for a in alerts if a.get("severity") == "high")
    medium = sum(1 for a in alerts if a.get("severity") == "medium")
    low = sum(1 for a in alerts if a.get("severity") == "low")

    severity_colors = {
        "high": "#f44336",
        "medium": "#ffc107",
        "low": "#2196f3",
    }

    rows = ""
    for a in alerts[:10]:
        color = severity_colors.get(a.get("severity", ""), "#8b90a5")
        rows += f"""
        <tr>
            <td style="padding:8px 12px;border-bottom:1px solid #2d3350;">
                <span style="color:{color};font-weight:600;">{a.get('severity','').upper()}</span>
            </td>
            <td style="padding:8px 12px;border-bottom:1px solid #2d3350;">{a.get('job_name','')}</td>
            <td style="padding:8px 12px;border-bottom:1px solid #2d3350;color:#8b90a5;">{a.get('message','')}</td>
            <td style="padding:8px 12px;border-bottom:1px solid #2d3350;color:#8b90a5;">{a.get('owner','')}</td>
        </tr>"""

    return f"""
    <html>
    <body style="margin:0;padding:20px;background:#0f1117;color:#e8eaf0;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,sans-serif;">
        <div style="max-width:700px;margin:0 auto;">
            <div style="background:linear-gradient(135deg,#ff6f00,#ff9100);padding:16px 24px;border-radius:12px 12px 0 0;">
                <h1 style="margin:0;font-size:18px;color:white;">Jobs Observability Alert Report</h1>
            </div>
            <div style="background:#1e2235;padding:24px;border:1px solid #2d3350;border-top:none;border-radius:0 0 12px 12px;">
                <div style="display:flex;gap:16px;margin-bottom:24px;">
                    <div style="flex:1;background:#252a40;border-radius:8px;padding:12px;text-align:center;">
                        <div style="font-size:24px;font-weight:700;color:#f44336;">{high}</div>
                        <div style="font-size:11px;color:#8b90a5;text-transform:uppercase;">High</div>
                    </div>
                    <div style="flex:1;background:#252a40;border-radius:8px;padding:12px;text-align:center;">
                        <div style="font-size:24px;font-weight:700;color:#ffc107;">{medium}</div>
                        <div style="font-size:11px;color:#8b90a5;text-transform:uppercase;">Medium</div>
                    </div>
                    <div style="flex:1;background:#252a40;border-radius:8px;padding:12px;text-align:center;">
                        <div style="font-size:24px;font-weight:700;color:#2196f3;">{low}</div>
                        <div style="font-size:11px;color:#8b90a5;text-transform:uppercase;">Low</div>
                    </div>
                    <div style="flex:1;background:#252a40;border-radius:8px;padding:12px;text-align:center;">
                        <div style="font-size:24px;font-weight:700;">{len(alerts)}</div>
                        <div style="font-size:11px;color:#8b90a5;text-transform:uppercase;">Total</div>
                    </div>
                </div>

                <table style="width:100%;border-collapse:collapse;font-size:13px;">
                    <thead>
                        <tr style="border-bottom:2px solid #2d3350;">
                            <th style="padding:8px 12px;text-align:left;color:#8b90a5;">Severity</th>
                            <th style="padding:8px 12px;text-align:left;color:#8b90a5;">Job</th>
                            <th style="padding:8px 12px;text-align:left;color:#8b90a5;">Message</th>
                            <th style="padding:8px 12px;text-align:left;color:#8b90a5;">Owner</th>
                        </tr>
                    </thead>
                    <tbody>{rows}</tbody>
                </table>

                {f'<p style="color:#8b90a5;font-size:12px;margin-top:12px;">Showing top 10 of {len(alerts)} alerts.</p>' if len(alerts) > 10 else ''}
            </div>
            <p style="color:#8b90a5;font-size:11px;text-align:center;margin-top:16px;">
                Sent by Jobs Observability App
            </p>
        </div>
    </body>
    </html>
    """
