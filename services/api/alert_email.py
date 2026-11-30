"""Deliver a tenant's new warning and critical alerts over SMTP."""

import logging
import os
import smtplib
import ssl
from email.message import EmailMessage

from .db import transaction

logger = logging.getLogger(__name__)

PENDING_ALERTS = """
SELECT DISTINCT ON (a.device_id) a.id, a.device_id, a.tenant_id, a.kind,
       a.message, a.raised_at, d.label,
       (SELECT temp_c FROM readings r WHERE r.device_id = d.id
        AND r.ts <= a.raised_at ORDER BY r.ts DESC LIMIT 1) AS temp_c,
       ARRAY(SELECT email::text FROM users WHERE tenant_id = a.tenant_id
             AND role IN ('owner', 'admin')) AS recipients
FROM alerts a JOIN devices d ON d.id = a.device_id AND d.tenant_id = a.tenant_id
WHERE a.email_pending_at > now() - interval '1 hour'
  AND a.severity IN ('warning', 'critical')
  AND (d.last_alert_email_at IS NULL OR d.last_alert_email_at <= now() - interval '1 hour')
ORDER BY a.device_id, a.email_pending_at, a.id
LIMIT 20
"""


def claim_alerts():
    """Reserve attempts before doing network I/O, including across API workers."""
    with transaction() as cur:
        cur.execute("SELECT pg_try_advisory_xact_lock(847206189) AS acquired")
        if not cur.fetchone()["acquired"]:
            return []
        cur.execute("""
            UPDATE alerts a SET email_pending_at = NULL FROM devices d
            WHERE a.device_id = d.id AND a.email_pending_at IS NOT NULL
              AND a.severity IN ('warning', 'critical')
              AND (a.email_pending_at <= now() - interval '1 hour'
                   OR a.email_pending_at <= d.last_alert_email_at + interval '1 hour')
        """)
        cur.execute(PENDING_ALERTS)
        alerts = cur.fetchall()
        if alerts:
            ids = [row["id"] for row in alerts]
            devices = [row["device_id"] for row in alerts if row["recipients"]]
            cur.execute("UPDATE alerts SET email_pending_at = NULL WHERE id = ANY(%s::uuid[])", (ids,))
            cur.execute("UPDATE devices SET last_alert_email_at = now() WHERE id = ANY(%s::uuid[])", (devices,))
        return alerts


def send_pending() -> None:
    host = os.getenv("KRIO_SMTP_HOST")
    sender = os.getenv("KRIO_SMTP_FROM")
    if not host or not sender:
        return
    port = int(os.getenv("KRIO_SMTP_PORT", "587"))
    username = os.getenv("KRIO_SMTP_USERNAME")
    password = os.getenv("KRIO_SMTP_PASSWORD")
    dashboard = os.getenv("KRIO_DASHBOARD_URL", "https://krio.scientivan.dev").rstrip("/")
    for alert in claim_alerts():
        if not alert["recipients"]:
            continue
        try:
            smtp_type = smtplib.SMTP_SSL if port == 465 else smtplib.SMTP
            tls = ssl.create_default_context()
            options = {"context": tls} if port == 465 else {}
            with smtp_type(host, port, timeout=5, **options) as smtp:
                if port != 465:
                    smtp.starttls(context=tls)
                if username:
                    smtp.login(username, password or "")
                email = EmailMessage()
                email["From"] = sender
                email["To"] = "undisclosed-recipients:;"
                email["Subject"] = f"KRIO: {alert['kind'].replace('_', ' ')}"
                temperature = alert["temp_c"]
                email.set_content("\n".join((
                    alert["message"],
                    f"Perangkat: {alert['label']}",
                    f"Suhu: {f'{temperature:.1f} °C' if temperature is not None else 'tidak tersedia'}",
                    f"Waktu: {alert['raised_at'].isoformat()}",
                    f"Dashboard: {dashboard}/devices/?id={alert['device_id']}",
                )))
                rejected = smtp.send_message(email, to_addrs=alert["recipients"])
                if rejected:
                    logger.warning("SMTP rejected some recipients for alert %s", alert["id"])
        except (ValueError, OSError, smtplib.SMTPException):
            logger.warning("SMTP could not send alert %s", alert["id"])
