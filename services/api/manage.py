"""Tenant-scoped management of devices, products and shipments (#39, #40, #41).

Reads are open to every role; writes need ``owner`` or ``admin`` (``Writer``).
Every query filters on the caller's tenant, so ids from another tenant behave
as if they did not exist (404).
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Literal
from uuid import UUID

import psycopg2
from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field, model_validator

from services.emulator.device_keys import device_key

from .auth import Authenticated, Writer
from .dashboard import SHIPMENTS_QUERY, Device, Shipment, device
from .db import transaction

router = APIRouter()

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

class ShipmentForm(BaseModel):
    device_id: UUID
    product_id: UUID
    origin: str = Field(min_length=1, max_length=160)
    destination: str = Field(min_length=1, max_length=160)
    handler_name: str | None = Field(default=None, max_length=120)


def _shipment(cur, shipment_id, tenant_id) -> dict:
    cur.execute(SHIPMENTS_QUERY + " AND s.id = %s", (tenant_id, str(shipment_id)))
    return cur.fetchone()


@router.post("/shipments", status_code=201, responses={409: {"description": "Device already has an active shipment"}})
def start_shipment(form: ShipmentForm, user: Writer) -> Shipment:
    tenant = str(user.tenant_id)
    try:
        with transaction() as cur:
            cur.execute(
                """
                SELECT (SELECT 1 FROM devices WHERE id = %s AND tenant_id = %s) AS device,
                       (SELECT 1 FROM products WHERE id = %s AND tenant_id = %s) AS product
                """,
                (str(form.device_id), tenant, str(form.product_id), tenant),
            )
            found = cur.fetchone()
            if not found["device"]:
                raise HTTPException(404, "Device not found")
            if not found["product"]:
                raise HTTPException(404, "Product not found")
            handler_name = (form.handler_name or "").strip() or None
            cur.execute(
                """
                INSERT INTO shipments (tenant_id, device_id, product_id, origin, destination, handler_name, started_at, status)
                VALUES (%s, %s, %s, %s, %s, %s, %s, 'active') RETURNING id
                """,
                (tenant, str(form.device_id), str(form.product_id), form.origin.strip(),
                 form.destination.strip(), handler_name, datetime.now(timezone.utc)),
            )
            return _shipment(cur, cur.fetchone()["id"], tenant)
    except psycopg2.IntegrityError as exc:
        if getattr(exc.diag, "constraint_name", "") == "shipments_one_active_per_device_uq":
            raise HTTPException(409, "Device already has an active shipment") from None
        raise


def _finish(shipment_id: UUID, user, status: Literal["completed", "aborted"]) -> dict:
    tenant = str(user.tenant_id)
    with transaction() as cur:
        cur.execute(
            """
            UPDATE shipments SET status = %s, ended_at = greatest(%s, started_at)
            WHERE id = %s AND tenant_id = %s AND status = 'active'
            """,
            (status, datetime.now(timezone.utc), str(shipment_id), tenant),
        )
        if cur.rowcount == 0:
            if _shipment(cur, shipment_id, tenant) is None:
                raise HTTPException(404, "Shipment not found")
            raise HTTPException(409, "Shipment is not active")
        return _shipment(cur, shipment_id, tenant)


@router.patch("/shipments/{shipment_id}/complete", responses={409: {"description": "Shipment is not active"}})
def complete_shipment(shipment_id: UUID, user: Writer) -> Shipment:
    return _finish(shipment_id, user, "completed")


@router.patch("/shipments/{shipment_id}/abort", responses={409: {"description": "Shipment is not active"}})
def abort_shipment(shipment_id: UUID, user: Writer) -> Shipment:
    return _finish(shipment_id, user, "aborted")
