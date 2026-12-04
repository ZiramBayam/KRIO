"""Scheduled temperature forecasts and their read endpoint (issue #112).

Replaces ``fn_forecast`` (#60) for the single-host demo. The job runs inside the
API scheduler. For every device with an active shipment and a fresh reading it
asks the forecast model for the 30 and 60 minute horizons and stores the rows
in ``forecasts``. A forecast is issued at the latest reading, so a device gets
new rows only when new telemetry arrives: every 5 minutes for cellular devices
and every 10 minutes for LoRa devices.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import AwareDatetime, BaseModel

from services.alerting.anomaly import FORECAST_FRESH
from services.alerting.timeline import simulation_time, wall_time

from .auth import Authenticated
from .db import transaction

logger = logging.getLogger(__name__)
router = APIRouter()

HISTORY = timedelta(hours=6)     # readings handed to the model
FRESH = FORECAST_FRESH    # skip devices that stopped sending

SQL_ACTIVE = """
SELECT s.device_id, s.id, s.started_at,
       (SELECT max(f.issued_at) FROM forecasts f WHERE f.device_id = s.device_id) AS last_issued,
       latest.ts, latest.time_scale
FROM shipments s
JOIN LATERAL (
    SELECT ts, time_scale FROM readings WHERE device_id = s.device_id AND shipment_id = s.id
    ORDER BY ts DESC LIMIT 1
) latest ON true
WHERE s.status = 'active'
"""

SQL_READINGS = """
SELECT ts, temp_c FROM readings
WHERE device_id = %s AND shipment_id = %s AND ts BETWEEN %s AND %s AND time_scale = %s
ORDER BY ts
"""

SQL_FIRST_HOUR_MIN = """
SELECT min(temp_c) FROM readings
WHERE device_id = %s AND shipment_id = %s AND ts <= %s AND time_scale = %s
"""

SQL_INSERT = """
INSERT INTO forecasts (device_id, issued_at, horizon_min, target_ts, predicted_c, model_version)
VALUES (%s, %s, %s, %s, %s, %s)
"""


def refresh_forecasts(conn, model, now: datetime | None = None) -> int:
    """Store new forecasts for devices on an active shipment; returns rows written."""
    if model is None:
        return 0
    now = now or datetime.now(timezone.utc)
    written = 0
    with conn.cursor() as cur:
        cur.execute(SQL_ACTIVE)
        for device_id, shipment_id, started_at, last_issued, anchor, scale in cur.fetchall():
            if (now - anchor) * scale > FRESH or (last_issued is not None and anchor <= last_issued):
                continue
            cur.execute(SQL_READINGS, (device_id, shipment_id, anchor - HISTORY / scale, anchor, scale))
            readings = [(simulation_time(ts, anchor, scale), float(temp)) for ts, temp in cur.fetchall()]
            if not readings:
                continue
            if scale > 1.0:
                started_at = wall_time(readings[0][0], anchor, scale)
            cur.execute(SQL_FIRST_HOUR_MIN, (device_id, shipment_id, started_at + timedelta(hours=1) / scale, scale))
            first_hour_min = cur.fetchone()[0]
            try:
                rows = model.forecast(
                    readings, started_at=simulation_time(started_at, anchor, scale),
                    start_temp_c=None if first_hour_min is None else float(first_hour_min),
                )
            except Exception:  # noqa: BLE001 - one bad device must not stop the others
                logger.warning("Forecast failed for device %s", device_id, exc_info=True)
                continue
            for row in rows:
                if row["horizon_min"] not in (30, 60):
                    continue
                cur.execute(SQL_INSERT, (
                    device_id, wall_time(row["issued_at"], anchor, scale), row["horizon_min"],
                    wall_time(row["target_ts"], anchor, scale),
                    float(row["predicted_c"]), row["model_version"],
                ))
                written += 1
    return written


class ForecastPoint(BaseModel):
    horizon_min: Literal[30, 60]
    target_ts: datetime
    predicted_c: float
    model_version: str


class Forecast(ForecastPoint):
    issued_at: datetime


class ShipmentForecast(BaseModel):
    issued_at: datetime | None
    items: list[ForecastPoint]
    stale: bool


@router.get("/shipments/{shipment_id}/forecast")
def shipment_forecast(shipment_id: UUID, user: Authenticated) -> ShipmentForecast:
    """The latest 30- and 60-minute forecast issued for the shipment's device."""
    with transaction() as cur:
        cur.execute(
            "SELECT device_id FROM shipments WHERE id = %s AND tenant_id = %s",
            (str(shipment_id), str(user.tenant_id)),
        )
        shipment = cur.fetchone()
        if not shipment:
            raise HTTPException(404, "Shipment not found")
        device_id = shipment["device_id"]
        cur.execute(
            """
            SELECT f.issued_at, f.horizon_min, f.target_ts, f.predicted_c, f.model_version,
                   coalesce(r.time_scale, 1) AS time_scale
            FROM forecasts f LEFT JOIN readings r ON (r.device_id, r.ts) = (f.device_id, f.issued_at)
            WHERE f.device_id = %s AND f.issued_at = (SELECT max(issued_at) FROM forecasts WHERE device_id = %s)
            ORDER BY f.horizon_min
            """,
            (device_id, device_id),
        )
        rows = cur.fetchall()
    issued_at = rows[0]["issued_at"] if rows else None
    stale = issued_at is None or (datetime.now(timezone.utc) - issued_at) * rows[0]["time_scale"] > FRESH
    return ShipmentForecast(issued_at=issued_at, items=[] if stale else rows, stale=stale)


@router.get("/forecasts")
def forecasts(
    device_id: UUID, user: Authenticated,
    from_at: AwareDatetime | None = Query(default=None, alias="from"),
    to: AwareDatetime | None = None,
) -> list[Forecast]:
    """Forecasts issued for one device, oldest first (default: the last 6 hours)."""
    end = to or datetime.now(timezone.utc)
    start = from_at or end - HISTORY
    if not timedelta(0) < end - start <= timedelta(days=7):
        raise HTTPException(400, "Forecast range must be positive and at most 7 days")
    with transaction() as cur:
        cur.execute(
            "SELECT 1 FROM devices WHERE id = %s AND tenant_id = %s",
            (str(device_id), str(user.tenant_id)),
        )
        if not cur.fetchone():
            raise HTTPException(404, "Device not found")
        cur.execute(
            """
            SELECT issued_at, horizon_min, target_ts, predicted_c, model_version
            FROM forecasts
            WHERE device_id = %s AND issued_at >= %s AND issued_at <= %s
            ORDER BY issued_at, horizon_min
            """,
            (str(device_id), start, end),
        )
        return cur.fetchall()
