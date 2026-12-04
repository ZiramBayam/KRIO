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

from .auth import Authenticated
from .db import transaction

logger = logging.getLogger(__name__)
router = APIRouter()

HISTORY = timedelta(hours=6)     # readings handed to the model
FRESH = timedelta(minutes=25)    # skip devices that stopped sending

SQL_ACTIVE = """
SELECT s.device_id, s.id, s.started_at,
       (SELECT max(f.issued_at) FROM forecasts f WHERE f.device_id = s.device_id) AS last_issued
FROM shipments s
WHERE s.status = 'active'
"""

SQL_READINGS = """
SELECT ts, temp_c FROM readings
WHERE device_id = %s AND shipment_id = %s AND ts >= %s
ORDER BY ts
"""

SQL_FIRST_HOUR_MIN = """
SELECT min(temp_c) FROM readings
WHERE device_id = %s AND shipment_id = %s AND ts <= %s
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
        for device_id, shipment_id, started_at, last_issued in cur.fetchall():
            cur.execute(SQL_READINGS, (device_id, shipment_id, now - HISTORY))
            readings = [(ts, float(temp)) for ts, temp in cur.fetchall()]
            if not readings or now - readings[-1][0] > FRESH:
                continue
            if last_issued is not None and readings[-1][0] <= last_issued:
                continue
            cur.execute(SQL_FIRST_HOUR_MIN, (device_id, shipment_id, started_at + timedelta(hours=1)))
            first_hour_min = cur.fetchone()[0]
            try:
                rows = model.forecast(
                    readings, started_at=started_at,
                    start_temp_c=None if first_hour_min is None else float(first_hour_min),
                )
            except Exception:  # noqa: BLE001 - one bad device must not stop the others
                logger.warning("Forecast failed for device %s", device_id, exc_info=True)
                continue
            for row in rows:
                if row["horizon_min"] not in (30, 60):
                    continue
                cur.execute(SQL_INSERT, (
                    device_id, row["issued_at"], row["horizon_min"], row["target_ts"],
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
            SELECT issued_at, horizon_min, target_ts, predicted_c, model_version FROM forecasts
            WHERE device_id = %s AND issued_at = (SELECT max(issued_at) FROM forecasts WHERE device_id = %s)
            ORDER BY horizon_min
            """,
            (device_id, device_id),
        )
        rows = cur.fetchall()
    issued_at = rows[0]["issued_at"] if rows else None
    stale = issued_at is None or datetime.now(timezone.utc) - issued_at > FRESH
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
