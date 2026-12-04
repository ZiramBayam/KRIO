"""Sisa umur simpan per pengiriman (issue #66, F3)."""

from dataclasses import asdict
from datetime import datetime
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from services.alerting.scanner import forecast_model
from services.shelflife.repository import load_state

from .auth import Authenticated
from .db import transaction

router = APIRouter()


class ShelfLife(BaseModel):
    """Estimasi berbasis parameter literatur yang belum dikalibrasi lokal."""

    shipment_id: UUID
    updated_at: datetime | None = None
    accumulated_decay: float | None = None
    remaining_pct: float | None = None
    projected_pct_60m: float | None = None
    mkt_c: float | None = None
    projection_model_version: str | None = None
    has_simulated_readings: bool


@router.get("/shipments/{shipment_id}/shelf-life")
def shelf_life(shipment_id: UUID, user: Authenticated) -> ShelfLife:
    model = forecast_model()
    with transaction() as cur:
        with cur.connection.cursor() as plain:
            found, state = load_state(plain, str(shipment_id), str(user.tenant_id), model)
        if not found:
            raise HTTPException(404, "Shipment not found")
        cur.execute("""
            SELECT EXISTS (
                SELECT 1 FROM readings r JOIN shipments s ON r.device_id = s.device_id AND r.shipment_id = s.id
                WHERE s.id = %s AND s.tenant_id = %s AND r.simulated
            ) AS simulated
            """, (str(shipment_id), str(user.tenant_id)))
        simulated = cur.fetchone()["simulated"]
    return ShelfLife(shipment_id=shipment_id, has_simulated_readings=simulated, **(asdict(state) if state else {}))
