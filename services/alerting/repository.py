"""Akses basis data untuk peringatan KRIO (issue #48 dan #49).

Seluruh kueri difilter ``tenant_id`` mengikuti aturan isolasi tenant pada
PRD §10. Modul ini hanya membaca dan menulis; keputusan ada di ``rules.py``.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from psycopg2.extras import RealDictCursor

from .rules import KIND_PREDICTED, KIND_THRESHOLD, RESIDUAL_FAILURE_MARKER, AlertDraft, ThresholdAlert, ThresholdRange

# Pembacaan terbaru tiap perangkat yang sedang menjalani pengiriman aktif,
# beserta ambang produk yang dibawanya.
SQL_ACTIVE_READINGS = """
SELECT DISTINCT ON (d.id)
       d.id            AS device_id,
       d.tenant_id     AS tenant_id,
       d.device_id     AS device_code,
       d.label         AS device_label,
       s.id            AS shipment_id,
       p.temp_min_c    AS temp_min_c,
       p.temp_max_c    AS temp_max_c,
       r.ts            AS ts,
       r.temp_c        AS temp_c,
       r.time_scale    AS time_scale
FROM shipments s
JOIN devices  d ON d.id = s.device_id  AND d.tenant_id = s.tenant_id
JOIN products p ON p.id = s.product_id AND p.tenant_id = s.tenant_id
JOIN readings r ON r.device_id = d.id AND r.shipment_id = s.id
WHERE s.status = 'active'
ORDER BY d.id, r.ts DESC
"""

# Perangkat dengan pengiriman aktif beserta telemetri terakhirnya.
SQL_ACTIVE_DEVICES = """
SELECT d.id        AS device_id,
       d.tenant_id AS tenant_id,
       d.label     AS device_label,
       s.id        AS shipment_id,
       greatest(d.last_seen_at, (
           SELECT r.ts FROM readings r WHERE r.device_id = d.id ORDER BY r.ts DESC LIMIT 1
       )) AS last_seen_at,
       d.link_type AS link_type
FROM shipments s
JOIN devices d ON d.id = s.device_id AND d.tenant_id = s.tenant_id
WHERE s.status = 'active'
"""

SQL_LAST_ALERT = """
SELECT max(raised_at)
FROM alerts
WHERE tenant_id = %(tenant)s AND device_id = %(device)s AND kind = %(kind)s
    AND (%(containing)s::text IS NULL OR strpos(message, %(containing)s) > 0)
    AND (%(excluding)s::text IS NULL OR strpos(message, %(excluding)s) = 0)
"""

SQL_INSERT_ALERT = """
INSERT INTO alerts
    (tenant_id, shipment_id, device_id, kind, severity, raised_at, message, predicted_for, resolved_at)
VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
RETURNING id
"""

# Konteks pengiriman aktif untuk detektor anomali. "Awal" adalah satu jam pertama
# pembacaan; "dingin" adalah pertama kali suhu mencapai batas atas produk.
SQL_ACTIVE_SHIPMENTS = """
SELECT d.id, d.tenant_id, d.label, d.device_id, s.id, s.started_at, p.temp_min_c, p.temp_max_c,
       (SELECT min(r.temp_c) FROM readings r
         WHERE r.device_id = d.id AND r.shipment_id = s.id
           AND r.ts <= (SELECT min(f.ts) FROM readings f
                         WHERE f.device_id = d.id AND f.shipment_id = s.id) + interval '1 hour'),
       (SELECT min(r.ts) FROM readings r
         WHERE r.device_id = d.id AND r.shipment_id = s.id AND r.temp_c <= p.temp_max_c),
       latest.ts, latest.temp_c, coalesce(latest.time_scale, 1)
FROM shipments s
JOIN devices  d ON d.id = s.device_id  AND d.tenant_id = s.tenant_id
JOIN products p ON p.id = s.product_id AND p.tenant_id = s.tenant_id
LEFT JOIN LATERAL (
    SELECT r.ts, r.temp_c, r.time_scale
    FROM readings r WHERE r.device_id = d.id AND r.shipment_id = s.id
    ORDER BY r.ts DESC LIMIT 1
) latest ON true
WHERE s.status = 'active'
"""

SQL_SHIPMENT_READINGS = """
SELECT ts, temp_c FROM readings
WHERE device_id = %s AND shipment_id = %s AND ts BETWEEN %s AND %s AND time_scale = %s
ORDER BY ts
"""

# Perangkat yang kembali mengirim setelah peringatan offline terbit.
SQL_RESOLVE_OFFLINE = """
UPDATE alerts a
SET resolved_at = r.last_ts
FROM (SELECT device_id, max(ts) AS last_ts FROM readings GROUP BY device_id) r
WHERE a.device_id = r.device_id
  AND a.kind = 'DEVICE_OFFLINE'
  AND a.resolved_at IS NULL
  AND r.last_ts > a.raised_at
RETURNING a.id
"""


@dataclass(frozen=True)
class DeviceReading:
    """Pembacaan terbaru satu perangkat beserta konteks pengirimannya."""

    device_id: str
    tenant_id: str
    device_label: str
    shipment_id: str
    thresholds: ThresholdRange
    ts: datetime
    temp_c: float
    time_scale: float = 1.0


@dataclass(frozen=True)
class DeviceStatus:
    """Perangkat dengan pengiriman aktif dan waktu telemetri terakhirnya."""

    device_id: str
    tenant_id: str
    device_label: str
    shipment_id: str
    last_seen_at: datetime | None
    link_type: str = "cellular"


@dataclass(frozen=True)
class ActiveShipment:
    """Pengiriman aktif beserta konteks yang dibutuhkan detektor anomali."""

    device_id: str
    tenant_id: str
    device_label: str
    shipment_id: str
    started_at: datetime
    thresholds: ThresholdRange
    start_temp_c: float | None
    cold_since: datetime | None
    last_reading_at: datetime | None
    latest_temp_c: float | None
    time_scale: float


class AlertRepository:
    """Pembungkus kueri peringatan di atas satu koneksi psycopg2."""

    def __init__(self, conn) -> None:
        self.conn = conn

    def latest_readings(self) -> list[DeviceReading]:
        with self.conn.cursor() as cur:
            cur.execute(SQL_ACTIVE_READINGS)
            return [
                DeviceReading(
                    device_id=row[0],
                    tenant_id=row[1],
                    device_label=row[3] or row[2],
                    shipment_id=row[4],
                    thresholds=ThresholdRange(float(row[5]), float(row[6])),
                    ts=row[7],
                    temp_c=float(row[8]),
                    time_scale=float(row[9]),
                )
                for row in cur.fetchall()
            ]

    def active_devices(self) -> list[DeviceStatus]:
        with self.conn.cursor() as cur:
            cur.execute(SQL_ACTIVE_DEVICES)
            return [
                DeviceStatus(
                    device_id=row[0],
                    tenant_id=row[1],
                    device_label=row[2],
                    shipment_id=row[3],
                    last_seen_at=row[4],
                    link_type=row[5],
                )
                for row in cur.fetchall()
            ]

    def last_alert_at(
        self,
        tenant_id: str,
        device_id: str,
        kind: str,
        *,
        containing: str | None = None,
        excluding: str | None = None,
    ) -> datetime | None:
        """Peringatan terakhir sejenis, bisa disaring menurut penanda pada pesan."""
        with self.conn.cursor() as cur:
            cur.execute(
                SQL_LAST_ALERT,
                {
                    "tenant": tenant_id,
                    "device": device_id,
                    "kind": kind,
                    "containing": containing,
                    "excluding": excluding,
                },
            )
            return cur.fetchone()[0]

    def last_threshold_alert(self, tenant_id: str, device_id: str) -> ThresholdAlert | None:
        with self.conn.cursor() as cur:
            cur.execute("""
                SELECT a.raised_at, a.severity, r.temp_c, p.temp_min_c, p.temp_max_c
                FROM alerts a
                LEFT JOIN readings r ON (r.device_id, r.ts) = (a.device_id, a.raised_at)
                LEFT JOIN shipments s ON (s.tenant_id, s.id) = (a.tenant_id, a.shipment_id)
                LEFT JOIN products p ON (p.tenant_id, p.id) = (s.tenant_id, s.product_id)
                WHERE a.tenant_id = %s AND a.device_id = %s AND a.kind = %s AND strpos(a.message, %s) = 0
                ORDER BY a.raised_at DESC, a.id DESC LIMIT 1
                """, (tenant_id, device_id, KIND_THRESHOLD, RESIDUAL_FAILURE_MARKER))
            row = cur.fetchone()
        if not row:
            return None
        raised_at, severity, temp, low, high = row
        deviation = ThresholdRange(low, high).deviation_c(temp) if None not in (temp, low, high) else None
        return ThresholdAlert(raised_at, severity, deviation)

    def recent_forecasts(self, shipment: ActiveShipment, now: datetime) -> list[dict]:
        with self.conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute("""
                WITH recent AS (
                    SELECT DISTINCT issued_at FROM forecasts
                    WHERE device_id = %s AND issued_at BETWEEN %s AND %s
                    ORDER BY issued_at DESC LIMIT 2
                )
                SELECT f.issued_at, f.horizon_min, f.target_ts, f.predicted_c, f.model_version
                FROM forecasts f JOIN recent USING (issued_at)
                WHERE f.device_id = %s
                ORDER BY f.issued_at DESC, f.horizon_min
                """, (shipment.device_id, shipment.started_at, now, shipment.device_id))
            return cur.fetchall()

    def resolve_predictions(self, shipment: ActiveShipment, first_safe_at: datetime, resolved_at: datetime) -> None:
        with self.conn.cursor() as cur:
            cur.execute("""
                UPDATE alerts SET resolved_at = %s
                WHERE tenant_id = %s AND shipment_id = %s AND kind = %s AND raised_at < %s AND resolved_at IS NULL
                """, (resolved_at, shipment.tenant_id, shipment.shipment_id, KIND_PREDICTED, first_safe_at))

    def active_shipments(self) -> list[ActiveShipment]:
        with self.conn.cursor() as cur:
            cur.execute(SQL_ACTIVE_SHIPMENTS)
            return [
                ActiveShipment(
                    device_id=row[0],
                    tenant_id=row[1],
                    device_label=row[2] or row[3],
                    shipment_id=row[4],
                    started_at=row[5],
                    thresholds=ThresholdRange(float(row[6]), float(row[7])),
                    start_temp_c=None if row[8] is None else float(row[8]),
                    cold_since=row[9],
                    last_reading_at=row[10],
                    latest_temp_c=row[11],
                    time_scale=float(row[12]),
                )
                for row in cur.fetchall()
            ]

    def shipment_readings(
        self, shipment: ActiveShipment, since: datetime
    ) -> list[tuple[datetime, float]]:
        with self.conn.cursor() as cur:
            cur.execute(SQL_SHIPMENT_READINGS, (
                shipment.device_id, shipment.shipment_id, since, shipment.last_reading_at, shipment.time_scale,
            ))
            return [(row[0], float(row[1])) for row in cur.fetchall()]

    def insert_alert(
        self, tenant_id: str, device_id: str, shipment_id: str | None, draft: AlertDraft
    ) -> str:
        with self.conn.cursor() as cur:
            cur.execute(
                SQL_INSERT_ALERT,
                (
                    tenant_id,
                    shipment_id,
                    device_id,
                    draft.kind,
                    draft.severity,
                    draft.raised_at,
                    draft.message,
                    draft.predicted_for,
                    draft.resolved_at,
                ),
            )
            return cur.fetchone()[0]

    def resolve_recovered_offline(self) -> int:
        """Menutup peringatan DEVICE_OFFLINE bila perangkat kembali mengirim."""
        with self.conn.cursor() as cur:
            cur.execute(SQL_RESOLVE_OFFLINE)
            return len(cur.fetchall())
