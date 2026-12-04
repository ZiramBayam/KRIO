"""Tenant-scoped device, reading, alert and shipment views."""

from base64 import b64decode, urlsafe_b64encode
from binascii import Error as Base64Error
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import AwareDatetime, BaseModel, Field

from services.alerting.rules import offline_after

from .auth import Authenticated, Writer
from .db import transaction
from .simulation import time_scale

router = APIRouter()

DEVICE_QUERY = """
SELECT d.id, d.device_id, d.label, d.link_type, greatest(d.last_seen_at, r.ts) AS last_seen_at,
       r.temp_c, r.batt_v, r.rh_pct, r.rssi, r.ts AS reading_at,
       p.temp_min_c, p.temp_max_c,
       CASE
           WHEN d.link_type = 'lora' THEN d.static_lat
           ELSE coalesce(r.lat, g.lat)
       END AS lat,
       CASE
           WHEN d.link_type = 'lora' THEN d.static_lon
           ELSE coalesce(r.lon, g.lon)
       END AS lon,
       CASE
           WHEN d.link_type = 'lora' AND d.static_lat IS NOT NULL AND d.static_lon IS NOT NULL THEN 'static'
           WHEN d.link_type = 'cellular'
                AND coalesce(r.lat, g.lat) IS NOT NULL
                AND coalesce(r.lon, g.lon) IS NOT NULL THEN 'gps'
           ELSE NULL
       END AS location_source
FROM devices d
LEFT JOIN LATERAL (
    SELECT temp_c, batt_v, rh_pct, rssi, lat, lon, ts FROM readings
    WHERE device_id = d.id ORDER BY ts DESC LIMIT 1
) r ON true
LEFT JOIN LATERAL (
    SELECT lat, lon FROM readings
    WHERE device_id = d.id AND d.link_type = 'cellular' AND lat IS NOT NULL AND lon IS NOT NULL
    ORDER BY ts DESC LIMIT 1
) g ON (d.link_type = 'cellular' AND (r.lat IS NULL OR r.lon IS NULL))
LEFT JOIN shipments s ON s.device_id = d.id AND s.tenant_id = d.tenant_id AND s.status = 'active'
LEFT JOIN products p ON p.id = s.product_id AND p.tenant_id = d.tenant_id
WHERE d.tenant_id = %s
"""

MAX_TRACK_POINTS = 500


class Device(BaseModel):
    id: UUID
    device_id: str
    label: str
    link_type: Literal["cellular", "lora"]
    last_seen_at: datetime | None
    reading_at: datetime | None
    temp_c: float | None
    batt_v: float | None
    rh_pct: float | None
    rssi: int | None
    temp_min_c: float | None
    temp_max_c: float | None
    lat: float | None
    lon: float | None
    location_source: Literal["gps", "static"] | None
    status: Literal["online", "offline"]


def device_status(row, now):
    last_seen = row["last_seen_at"]
    scale = time_scale(str(row["id"]))
    online = last_seen is not None and (now - last_seen) * scale <= offline_after(row["link_type"])
    return dict(row, last_seen_at=last_seen, status="online" if online else "offline")


@router.get("/devices")
def devices(user: Authenticated) -> list[Device]:
    with transaction() as cur:
        cur.execute(DEVICE_QUERY + " ORDER BY d.label, d.id", (str(user.tenant_id),))
        now = datetime.now(timezone.utc)
        return [device_status(row, now) for row in cur.fetchall()]


@router.get("/devices/{device_id}")
def device(device_id: UUID, user: Authenticated) -> Device:
    with transaction() as cur:
        cur.execute(DEVICE_QUERY + " AND d.id = %s", (str(user.tenant_id), str(device_id)))
        row = cur.fetchone()
    if not row:
        raise HTTPException(404, "Device not found")
    return device_status(row, datetime.now(timezone.utc))


class TrackPoint(BaseModel):
    ts: datetime
    lat: float
    lon: float


def _downsample_track(rows: list[dict], limit: int = MAX_TRACK_POINTS) -> list[dict]:
    total = len(rows)
    if total <= limit:
        return rows
    # Preserve first and last points with uniform index sampling across the window.
    return [rows[round(i * (total - 1) / (limit - 1))] for i in range(limit)]


@router.get("/devices/{device_id}/track")
def device_track(
    device_id: UUID,
    user: Authenticated,
    from_at: AwareDatetime | None = Query(default=None, alias="from"),
    to: AwareDatetime | None = None,
) -> list[TrackPoint]:
    end = to or datetime.now(timezone.utc)
    start = from_at or end - timedelta(hours=1)
    if not timedelta(0) < end - start <= timedelta(hours=24):
        raise HTTPException(400, "Track range must be positive and at most 24 hours")
    with transaction() as cur:
        cur.execute(
            "SELECT link_type FROM devices WHERE id = %s AND tenant_id = %s",
            (str(device_id), str(user.tenant_id)),
        )
        dev = cur.fetchone()
        if not dev:
            raise HTTPException(404, "Device not found")
        if dev["link_type"] != "cellular":
            return []
        cur.execute(
            """
            SELECT ts, lat, lon FROM readings
            WHERE device_id = %s AND ts >= %s AND ts <= %s
              AND lat IS NOT NULL AND lon IS NOT NULL
            ORDER BY ts ASC
            """,
            (str(device_id), start, end),
        )
        rows = cur.fetchall()
    return _downsample_track(rows)


class ReadingBucket(BaseModel):
    ts: datetime
    temp_c: float
    count: int
    buffered: bool
    simulated: bool


Bucket = Literal["10s", "1m", "5m", "1h"]
BUCKET_SECONDS = {"10s": 10, "1m": 60, "5m": 300, "1h": 3600}
READING_BUCKET_QUERY = """
SELECT date_bin(make_interval(secs => %s), r.ts, TIMESTAMPTZ 'epoch') AS ts,
       sum(r.temp_c::double precision * r.sample_count) / sum(r.sample_count) AS temp_c,
       sum(r.sample_count) AS count, bool_or(r.buffered) AS buffered, bool_or(r.simulated) AS simulated
FROM readings r
WHERE r.device_id = %s AND r.ts BETWEEN %s AND %s
GROUP BY 1 ORDER BY 1
"""


@router.get("/readings")
def readings(
    device_id: UUID, user: Authenticated,
    from_at: AwareDatetime | None = Query(default=None, alias="from"),
    to: AwareDatetime | None = None, bucket: Bucket = "5m",
) -> list[ReadingBucket]:
    end = to or datetime.now(timezone.utc)
    start = from_at or end - timedelta(hours=24)
    if not timedelta(0) < end - start <= timedelta(days=7):
        raise HTTPException(400, "Reading range must be positive and at most 7 days")
    with transaction() as cur:
        cur.execute(
            "SELECT 1 FROM devices WHERE id = %s AND tenant_id = %s",
            (str(device_id), str(user.tenant_id)),
        )
        if not cur.fetchone():
            raise HTTPException(404, "Device not found")
        cur.execute(READING_BUCKET_QUERY, (BUCKET_SECONDS[bucket], str(device_id), start, end))
        return cur.fetchall()


class Alert(BaseModel):
    id: UUID
    device_id: UUID
    shipment_id: UUID | None
    kind: str
    severity: Literal["info", "warning", "critical"]
    message: str
    raised_at: datetime
    predicted_for: datetime | None
    resolved_at: datetime | None
    acked_by: UUID | None
    simulated: bool


ALERT_COLUMNS = """
a.id, a.device_id, a.shipment_id, a.kind, a.severity, a.message, a.raised_at, a.predicted_for,
a.resolved_at, a.acked_by, EXISTS (
    SELECT 1 FROM readings r
    WHERE r.device_id = a.device_id AND r.simulated
      AND r.ts BETWEEN a.raised_at - interval '15 minutes' AND a.raised_at + interval '1 minute'
) AS simulated
"""


@router.get("/alerts")
def alerts(user: Authenticated, status: Literal["active", "resolved", "all"] = "active") -> list[Alert]:
    condition = {
        "active": " AND resolved_at IS NULL",
        "resolved": " AND resolved_at IS NOT NULL",
        "all": "",
    }[status]
    with transaction() as cur:
        cur.execute(
            f"SELECT {ALERT_COLUMNS} FROM alerts a WHERE tenant_id = %s"
            f"{condition} ORDER BY raised_at DESC, id LIMIT 200",
            (str(user.tenant_id),),
        )
        return cur.fetchall()


@router.post("/alerts/{alert_id}/ack")
def acknowledge(alert_id: UUID, user: Writer) -> Alert:
    with transaction() as cur:
        cur.execute(
            f"""
            UPDATE alerts a SET acked_by = coalesce(acked_by, %s), resolved_at = coalesce(resolved_at, now())
            WHERE id = %s AND tenant_id = %s
            RETURNING {ALERT_COLUMNS}
            """,
            (str(user.id), str(alert_id), str(user.tenant_id)),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(404, "Alert not found")
    return row


class ShipmentRoute(BaseModel):
    origin_lat: float | None = Field(default=None, ge=-90, le=90)
    origin_lon: float | None = Field(default=None, ge=-180, le=180)
    destination_lat: float | None = Field(default=None, ge=-90, le=90)
    destination_lon: float | None = Field(default=None, ge=-180, le=180)
    route_distance_km: float | None = Field(default=None, ge=0, le=20_000)


class Shipment(ShipmentRoute):
    id: UUID
    device_id: UUID
    device_label: str
    product_id: UUID
    product_name: str
    origin: str
    destination: str
    handler_name: str | None
    status: str
    started_at: datetime
    ended_at: datetime | None
    temp_min_c: float
    temp_max_c: float


SHIPMENTS_QUERY = """
SELECT s.id, s.device_id, d.label AS device_label, s.product_id, p.name AS product_name,
       s.origin, s.destination, s.handler_name, s.status, s.started_at, s.ended_at, p.temp_min_c, p.temp_max_c,
       s.origin_lat, s.origin_lon, s.destination_lat, s.destination_lon, s.route_distance_km
FROM shipments s
JOIN devices d ON d.id = s.device_id AND d.tenant_id = s.tenant_id
JOIN products p ON p.id = s.product_id AND p.tenant_id = s.tenant_id
WHERE s.tenant_id = %s
"""


@router.get("/shipments")
def shipments(user: Authenticated) -> list[Shipment]:
    with transaction() as cur:
        cur.execute(SHIPMENTS_QUERY + " ORDER BY s.started_at DESC, s.id", (str(user.tenant_id),))
        return cur.fetchall()


@router.get("/shipments/{shipment_id}")
def shipment(shipment_id: UUID, user: Authenticated) -> Shipment:
    with transaction() as cur:
        cur.execute(SHIPMENTS_QUERY + " AND s.id = %s", (str(user.tenant_id), str(shipment_id)))
        row = cur.fetchone()
    if not row:
        raise HTTPException(404, "Shipment not found")
    return row



class ShipmentReadingsPage(BaseModel):
    items: list[ReadingBucket]
    next_cursor: str | None


def _after_bucket(cursor: str, interval: int) -> datetime:
    try:
        raw = b64decode(cursor, altchars=b"-_", validate=True)
        epoch = int(raw)
        if raw != str(epoch).encode() or epoch % interval:
            raise ValueError
        return datetime.fromtimestamp(epoch + interval, tz=timezone.utc)
    except (Base64Error, ValueError, OverflowError, OSError) as exc:
        raise HTTPException(422, "Invalid readings cursor") from exc


@router.get("/shipments/{shipment_id}/readings")
def shipment_readings(
    shipment_id: UUID, user: Authenticated,
    from_at: AwareDatetime | None = Query(default=None, alias="from"),
    to: AwareDatetime | None = None, bucket: Bucket = "5m",
    cursor: str | None = Query(default=None, max_length=32),
    limit: int = Query(default=2000, ge=1, le=5000),
) -> ShipmentReadingsPage:
    """Read up to 31 days of aggregated temperatures within the shipment window."""
    interval = BUCKET_SECONDS[bucket]
    after = _after_bucket(cursor, interval) if cursor is not None else None
    maximum_range = timedelta(days=31)
    with transaction() as cur:
        cur.execute(
            "SELECT device_id, started_at, ended_at FROM shipments WHERE tenant_id = %s AND id = %s",
            (str(user.tenant_id), str(shipment_id)),
        )
        row = cur.fetchone()
        if not row:
            raise HTTPException(404, "Shipment not found")
        if from_at is not None and to is not None and not timedelta(0) <= to - from_at <= maximum_range:
            raise HTTPException(422, "Reading range must be ordered and at most 31 days")
        start = max(row["started_at"], from_at) if from_at is not None else row["started_at"]
        end = row["ended_at"] or datetime.now(timezone.utc)
        if to is not None:
            end = min(end, to)
        if end - start > maximum_range:
            raise HTTPException(422, "Reading range must be at most 31 days")
        if after is not None:
            start = max(start, after)
        if end < start:
            return ShipmentReadingsPage(items=[], next_cursor=None)
        cur.execute(READING_BUCKET_QUERY + " LIMIT %s", (interval, row["device_id"], start, end, limit + 1))
        rows = cur.fetchall()
    items = rows[:limit]
    next_cursor = None
    if len(rows) > limit:
        next_cursor = urlsafe_b64encode(str(int(items[-1]["ts"].timestamp())).encode()).decode()
    return ShipmentReadingsPage(items=items, next_cursor=next_cursor)
