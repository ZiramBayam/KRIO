"""Tenant-scoped management of devices, products and shipments (#39, #40, #41).

Reads are open to every role; writes need ``owner`` or ``admin`` (``Writer``).
Every query filters on the caller's tenant, so ids from another tenant behave
as if they did not exist (404).
"""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta, timezone
from typing import Literal
from uuid import UUID

import psycopg2
from fastapi import APIRouter, HTTPException, Response
from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from services.emulator.device_keys import device_key

from .auth import Authenticated, User, Writer
from .dashboard import SHIPMENTS_QUERY, Device, Shipment, ShipmentRoute, device
from .db import transaction

router = APIRouter()
logger = logging.getLogger(__name__)

# Arrhenius defaults for fresh fish, used when a product form leaves them out.
# They match the seeded products and are literature values, not local calibration.
DEFAULT_EA_J_PER_MOL = 60000.0
DEFAULT_T_REF_K = 273.15


# ---------------------------------------------------------------- products (#40)

class ProductForm(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    temp_min_c: float = Field(ge=-60, le=60)
    temp_max_c: float = Field(ge=-60, le=60)
    shelf_life_ref_h: float = Field(gt=0, le=24 * 365)
    ea_j_per_mol: float = Field(default=DEFAULT_EA_J_PER_MOL, gt=0)
    t_ref_k: float = Field(default=DEFAULT_T_REF_K, gt=0)

    @model_validator(mode="after")
    def range_is_ordered(self):
        if self.temp_min_c >= self.temp_max_c:
            raise ValueError("temp_min_c must be lower than temp_max_c")
        return self


class Product(ProductForm):
    id: UUID


PRODUCT_COLUMNS = "id, name, temp_min_c, temp_max_c, shelf_life_ref_h, ea_j_per_mol, t_ref_k"


@router.get("/products")
def products(user: Authenticated) -> list[Product]:
    with transaction() as cur:
        cur.execute(
            f"SELECT {PRODUCT_COLUMNS} FROM products WHERE tenant_id = %s ORDER BY name, id",
            (str(user.tenant_id),),
        )
        return cur.fetchall()


@router.get("/products/{product_id}")
def product(product_id: UUID, user: Authenticated) -> Product:
    with transaction() as cur:
        cur.execute(
            f"SELECT {PRODUCT_COLUMNS} FROM products WHERE id = %s AND tenant_id = %s",
            (str(product_id), str(user.tenant_id)),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(404, "Product not found")
    return row


@router.post("/products", status_code=201)
def create_product(form: ProductForm, user: Writer) -> Product:
    with transaction() as cur:
        cur.execute(
            f"""
            INSERT INTO products (tenant_id, name, temp_min_c, temp_max_c, shelf_life_ref_h, ea_j_per_mol, t_ref_k)
            VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING {PRODUCT_COLUMNS}
            """,
            (str(user.tenant_id), form.name.strip(), form.temp_min_c, form.temp_max_c,
             form.shelf_life_ref_h, form.ea_j_per_mol, form.t_ref_k),
        )
        return cur.fetchone()


@router.put("/products/{product_id}")
def update_product(product_id: UUID, form: ProductForm, user: Writer) -> Product:
    with transaction() as cur:
        cur.execute(
            f"""
            UPDATE products SET name = %s, temp_min_c = %s, temp_max_c = %s,
                shelf_life_ref_h = %s, ea_j_per_mol = %s, t_ref_k = %s
            WHERE id = %s AND tenant_id = %s RETURNING {PRODUCT_COLUMNS}
            """,
            (form.name.strip(), form.temp_min_c, form.temp_max_c, form.shelf_life_ref_h,
             form.ea_j_per_mol, form.t_ref_k, str(product_id), str(user.tenant_id)),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(404, "Product not found")
    return row


@router.delete("/products/{product_id}", status_code=204,
               responses={409: {"description": "Product is used by a shipment"}})
def delete_product(product_id: UUID, user: Writer) -> Response:
    with transaction() as cur:
        cur.execute(
            "SELECT EXISTS (SELECT 1 FROM shipments WHERE product_id = %s AND tenant_id = %s)",
            (str(product_id), str(user.tenant_id)),
        )
        if cur.fetchone()["exists"]:
            raise HTTPException(409, "Product is used by a shipment and cannot be deleted")
        cur.execute("DELETE FROM products WHERE id = %s AND tenant_id = %s", (str(product_id), str(user.tenant_id)))
        if cur.rowcount == 0:
            raise HTTPException(404, "Product not found")
    return Response(status_code=204)


# ----------------------------------------------------------------- devices (#39)

class DeviceForm(BaseModel):
    device_id: str = Field(min_length=1, max_length=100, pattern=r"^[A-Za-z0-9._-]+$")
    label: str = Field(min_length=1, max_length=120)
    link_type: Literal["cellular", "lora"]
    static_lat: float | None = Field(default=None, ge=-90, le=90)
    static_lon: float | None = Field(default=None, ge=-180, le=180)

    @model_validator(mode="after")
    def lora_has_location(self):
        # LoRa boxes sit in cold storage, so their position is fixed (Aturan 3).
        if self.link_type == "lora" and (self.static_lat is None or self.static_lon is None):
            raise ValueError("LoRa devices need static_lat and static_lon")
        return self


class RegisteredDevice(Device):
    device_key: str = Field(description="X-Device-Key the device sends to POST /api/ingest")


def _unique_device_id(exc: psycopg2.IntegrityError) -> HTTPException:
    if getattr(exc.diag, "constraint_name", "") == "devices_device_id_key":
        return HTTPException(409, "Device ID is already registered")
    raise exc


@router.post("/devices", status_code=201, responses={409: {"description": "Device ID already registered"}})
def create_device(form: DeviceForm, user: Writer) -> RegisteredDevice:
    try:
        with transaction() as cur:
            cur.execute(
                """
                INSERT INTO devices (tenant_id, device_id, label, link_type, static_lat, static_lon)
                VALUES (%s, %s, %s, %s, %s, %s) RETURNING id
                """,
                (str(user.tenant_id), form.device_id, form.label.strip(), form.link_type,
                 form.static_lat, form.static_lon),
            )
            new_id = cur.fetchone()["id"]
    except psycopg2.IntegrityError as exc:
        raise _unique_device_id(exc) from None
    created = device(new_id, user)
    return RegisteredDevice(
        **Device.model_validate(created).model_dump(),
        device_key=device_key(os.environ["KRIO_DEVICE_SECRET"], form.device_id),
    )


@router.put("/devices/{device_id}", responses={409: {"description": "Device ID already registered"}})
def update_device(device_id: UUID, form: DeviceForm, user: Writer) -> Device:
    try:
        with transaction() as cur:
            cur.execute(
                """
                UPDATE devices SET device_id = %s, label = %s, link_type = %s, static_lat = %s, static_lon = %s
                WHERE id = %s AND tenant_id = %s
                """,
                (form.device_id, form.label.strip(), form.link_type, form.static_lat, form.static_lon,
                 str(device_id), str(user.tenant_id)),
            )
            if cur.rowcount == 0:
                raise HTTPException(404, "Device not found")
    except psycopg2.IntegrityError as exc:
        raise _unique_device_id(exc) from None
    return device(device_id, user)


class DevicePatch(BaseModel):
    model_config = ConfigDict(extra="forbid")

    label: str | None = Field(default=None, min_length=1, max_length=120, pattern=r"\S")
    static_lat: float | None = Field(default=None, ge=-90, le=90)
    static_lon: float | None = Field(default=None, ge=-180, le=180)


@router.patch("/devices/{device_id}")
def patch_device(device_id: UUID, form: DevicePatch, user: Writer) -> Device:
    scope = (str(device_id), str(user.tenant_id))
    with transaction() as cur:
        cur.execute(
            "SELECT label, link_type, static_lat, static_lon FROM devices "
            "WHERE id = %s AND tenant_id = %s FOR UPDATE",
            scope,
        )
        current = cur.fetchone()
        if not current:
            raise HTTPException(404, "Device not found")
        fields = current | form.model_dump(exclude_unset=True)
        if fields["label"] is None:
            raise HTTPException(422, "Label cannot be null")
        if fields["link_type"] == "lora" and (fields["static_lat"] is None or fields["static_lon"] is None):
            raise HTTPException(422, "LoRa devices need static_lat and static_lon")
        cur.execute(
            "UPDATE devices SET label = %s, static_lat = %s, static_lon = %s WHERE id = %s AND tenant_id = %s",
            (fields["label"].strip(), fields["static_lat"], fields["static_lon"], *scope),
        )
    return device(device_id, user)


class DeviceKey(BaseModel):
    device_id: str
    device_key: str


@router.get("/devices/{device_id}/key", responses={
    200: {"headers": {"Cache-Control": {"schema": {"type": "string", "example": "private, no-store"}}}},
    403: {"description": "Only an owner or admin may view the device key"},
    404: {"description": "Device not found"},
})
def reveal_device_key(device_id: UUID, response: Response, user: Writer) -> DeviceKey:
    with transaction() as cur:
        cur.execute(
            "SELECT device_id FROM devices WHERE id = %s AND tenant_id = %s",
            (str(device_id), str(user.tenant_id)),
        )
        row = cur.fetchone()
    if not row:
        raise HTTPException(404, "Device not found")
    code = row["device_id"]
    key = device_key(os.environ["KRIO_DEVICE_SECRET"], code)
    response.headers["Cache-Control"] = "private, no-store"
    logger.info("Device key for %s displayed by user %s", code, user.id)
    return DeviceKey(device_id=code, device_key=key)


@router.delete("/devices/{device_id}", status_code=204,
               responses={409: {"description": "Device has readings or shipments"}})
def delete_device(device_id: UUID, user: Writer) -> Response:
    """Delete a device that never sent data; devices with history are kept for audit."""
    with transaction() as cur:
        cur.execute(
            """
            SELECT EXISTS (SELECT 1 FROM readings WHERE device_id = %s)
                OR EXISTS (SELECT 1 FROM shipments WHERE device_id = %s AND tenant_id = %s) AS used
            """,
            (str(device_id), str(device_id), str(user.tenant_id)),
        )
        if cur.fetchone()["used"]:
            raise HTTPException(409, "Device has readings or shipments and cannot be deleted")
        cur.execute("DELETE FROM devices WHERE id = %s AND tenant_id = %s", (str(device_id), str(user.tenant_id)))
        if cur.rowcount == 0:
            raise HTTPException(404, "Device not found")
    return Response(status_code=204)


# --------------------------------------------------------------- shipments (#41)

class ShipmentForm(ShipmentRoute):
    device_id: UUID
    product_id: UUID
    origin: str = Field(min_length=1, max_length=160)
    destination: str = Field(min_length=1, max_length=160)
    handler_name: str | None = Field(default=None, max_length=120)
    started_at: AwareDatetime | None = Field(
        default=None, description="Defaults to now. At most 30 days in the past or 1 minute in the future.",
    )


ShipmentEndStatus = Literal["completed", "aborted"]
OVERLAP = "Shipment overlaps another shipment on this device"
NOT_ACTIVE = {409: {"description": "Shipment is not active"}}


class ShipmentFinish(BaseModel):
    status: ShipmentEndStatus
    ended_at: AwareDatetime | None = Field(
        default=None, description="Defaults to now. Cannot precede the start or exceed now by more than 1 minute.",
    )


def _shipment(cur, shipment_id, tenant_id) -> dict:
    cur.execute(SHIPMENTS_QUERY + " AND s.id = %s", (tenant_id, str(shipment_id)))
    return cur.fetchone()


@router.post("/shipments", status_code=201, responses={409: {"description": OVERLAP}})
def start_shipment(form: ShipmentForm, user: Writer) -> Shipment:
    tenant = str(user.tenant_id)
    device_id = str(form.device_id)
    try:
        with transaction() as cur:
            cur.execute("SELECT id FROM devices WHERE id = %s AND tenant_id = %s FOR UPDATE", (device_id, tenant))
            if not cur.fetchone():
                raise HTTPException(404, "Device not found")
            cur.execute("SELECT 1 FROM products WHERE id = %s AND tenant_id = %s", (str(form.product_id), tenant))
            if not cur.fetchone():
                raise HTTPException(404, "Product not found")

            now = datetime.now(timezone.utc)
            started_at = form.started_at or now
            if started_at < now - timedelta(days=30) or started_at > now + timedelta(minutes=1):
                raise HTTPException(422, "Start time must be within 30 days in the past and 1 minute in the future")
            cur.execute(
                """
                SELECT 1 FROM shipments WHERE tenant_id = %s AND device_id = %s AND
                    (status = 'active' OR (started_at <= %s AND coalesce(ended_at, %s) >= %s))
                LIMIT 1
                """,
                (tenant, device_id, max(now, started_at), now, started_at),
            )
            if cur.fetchone():
                raise HTTPException(409, OVERLAP)

            cur.execute(
                """
                INSERT INTO shipments (tenant_id, device_id, product_id, origin, destination, handler_name,
                                       started_at, status, origin_lat, origin_lon, destination_lat,
                                       destination_lon, route_distance_km)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'active', %s, %s, %s, %s, %s) RETURNING id
                """,
                (tenant, device_id, str(form.product_id), form.origin.strip(), form.destination.strip(),
                 (form.handler_name or "").strip() or None, started_at, form.origin_lat, form.origin_lon,
                 form.destination_lat, form.destination_lon, form.route_distance_km),
            )
            shipment_id = cur.fetchone()["id"]
            if started_at < now:
                cur.execute(
                    """
                    UPDATE readings SET shipment_id = %s
                    WHERE device_id = %s AND ts BETWEEN %s AND %s AND shipment_id IS NULL
                    """,
                    (shipment_id, device_id, started_at, now),
                )
            return _shipment(cur, shipment_id, tenant)
    except psycopg2.IntegrityError as exc:
        if getattr(exc.diag, "constraint_name", "") == "shipments_one_active_per_device_uq":
            raise HTTPException(409, OVERLAP) from None
        raise


def _finish(
    shipment_id: UUID, user: User, status: ShipmentEndStatus, ended_at: datetime | None = None,
) -> dict:
    tenant = str(user.tenant_id)
    scope = (str(shipment_id), tenant)
    with transaction() as cur:
        # Ingest and shipment creation lock this same row before using time windows.
        cur.execute(
            """
            SELECT d.id FROM devices d JOIN shipments s ON (s.tenant_id, s.device_id) = (d.tenant_id, d.id)
            WHERE s.id = %s AND s.tenant_id = %s FOR UPDATE OF d
            """,
            scope,
        )
        device_row = cur.fetchone()
        if not device_row:
            raise HTTPException(404, "Shipment not found")
        current = _shipment(cur, shipment_id, tenant)
        if current["status"] != "active":
            raise HTTPException(409, "Shipment is not active")
        now = datetime.now(timezone.utc)
        ended_at = ended_at or max(current["started_at"], now)
        if not current["started_at"] <= ended_at <= now + timedelta(minutes=1):
            raise HTTPException(422, "End time must be at or after the start and at most 1 minute in the future")
        cur.execute(
            "UPDATE shipments SET status = %s, ended_at = %s WHERE id = %s AND tenant_id = %s",
            (status, ended_at, *scope),
        )
        # A backdated finish frees readings after the new end for the next shipment.
        cur.execute(
            "UPDATE readings SET shipment_id = NULL WHERE device_id = %s AND shipment_id = %s AND ts > %s",
            (device_row["id"], str(shipment_id), ended_at),
        )
        return _shipment(cur, shipment_id, tenant)


@router.patch("/shipments/{shipment_id}", responses=NOT_ACTIVE)
def finish_shipment(shipment_id: UUID, form: ShipmentFinish, user: Writer) -> Shipment:
    return _finish(shipment_id, user, form.status, form.ended_at)


@router.patch("/shipments/{shipment_id}/complete", deprecated=True, responses=NOT_ACTIVE)
def complete_shipment(shipment_id: UUID, user: Writer) -> Shipment:
    return _finish(shipment_id, user, "completed")


@router.patch("/shipments/{shipment_id}/abort", deprecated=True, responses=NOT_ACTIVE)
def abort_shipment(shipment_id: UUID, user: Writer) -> Shipment:
    return _finish(shipment_id, user, "aborted")
