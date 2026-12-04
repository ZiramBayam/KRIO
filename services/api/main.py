"""FastAPI entry point for the KRIO demo."""

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from typing import Literal

import psycopg2
from dotenv import load_dotenv
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from services.alerting.scanner import forecast_model, scan
from services.shelflife.repository import refresh_active

from . import (
    alert_email, auth, dashboard, errors, forecasts, geocode, manage, packet_loss, quality, reports,
    shelflife, simulation, telemetry, users,
)
from .db import transaction

load_dotenv()
logger = logging.getLogger(__name__)


def scan_once():
    # Muat model sebelum mengunci agar pemindaian pertama tidak menahan kunci lama.
    forecast_model()
    conn = psycopg2.connect(os.environ["DATABASE_URL"], connect_timeout=5)
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_xact_lock(%s)", (847206183,))
            if cur.fetchone()[0]:
                return scan(conn, time_scale=simulation.time_scale)
    finally:
        conn.close()


def refresh_shelf_life_once() -> int | None:
    """Perbarui shelf_life_states untuk pengiriman aktif yang punya data baru (F3)."""
    model = forecast_model()
    conn = psycopg2.connect(os.environ["DATABASE_URL"], connect_timeout=5)
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_xact_lock(%s)", (847206185,))
            if cur.fetchone()[0]:
                return refresh_active(conn, model)
    finally:
        conn.close()


def refresh_forecasts_once() -> int | None:
    """Store new 30 and 60 minute forecasts for devices on an active shipment (#112)."""
    model = forecast_model()
    if model is None:
        return None
    conn = psycopg2.connect(os.environ["DATABASE_URL"], connect_timeout=5)
    try:
        with conn, conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_xact_lock(%s)", (847206187,))
            if cur.fetchone()[0]:
                return forecasts.refresh_forecasts(conn, model)
    finally:
        conn.close()


def run_monitoring_cycle():
    # Order the complete cycle across workers, in addition to the individual job locks.
    with transaction() as cur:
        cur.execute("SELECT pg_try_advisory_xact_lock(%s) AS acquired", (847206189,))
        if not cur.fetchone()["acquired"]:
            return
        for job in (refresh_forecasts_once, scan_once, refresh_shelf_life_once):
            try:
                job()
            except Exception:  # noqa: BLE001 - proceed to the next job if one fails
                logger.warning("Scheduled job %s failed", job.__name__, exc_info=True)


async def schedule_alerts(stop: asyncio.Event):
    while not stop.is_set():
        try:
            await asyncio.to_thread(run_monitoring_cycle)
        except psycopg2.Error:
            logger.warning("Scheduled monitoring cycle could not reach the database")
        try:
            # Scan faster while a dashboard simulation compresses time.
            await asyncio.wait_for(stop.wait(), timeout=5 if simulation.any_running() else 30)
        except TimeoutError:
            continue


async def schedule_email(stop: asyncio.Event):
    while not stop.is_set():
        try:
            await asyncio.to_thread(alert_email.send_pending)
        except Exception:
            logger.warning("Scheduled email delivery failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=30)
        except TimeoutError:
            continue


@asynccontextmanager
async def lifespan(app: FastAPI):
    for name in ("JWT_SECRET_KEY", "KRIO_DEVICE_SECRET"):
        value = os.getenv(name, "")
        if len(value.encode()) < 32 or value.startswith(("change-me-", "replace-with-")):
            raise RuntimeError(f"{name} must be a generated secret of at least 32 bytes")
    if not os.getenv("DATABASE_URL"):
        raise RuntimeError("DATABASE_URL is required")
    stop = asyncio.Event()
    tasks = [asyncio.create_task(worker(stop)) for worker in (schedule_alerts, schedule_email)]
    # Load the 343 MB freshness model now so the first photo upload is not slow.
    tasks.append(asyncio.create_task(asyncio.to_thread(quality.freshness_model)))
    try:
        yield
    finally:
        stop.set()
        await asyncio.gather(*tasks)


app = FastAPI(
    title="KRIO Demo API", version="1.0.0", lifespan=lifespan,
    responses={"default": {"model": errors.ErrorResponse, "description": "Error"},
               422: {"model": errors.ErrorResponse, "description": "Validation error"}},
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        origin.strip()
        for origin in os.getenv("KRIO_CORS_ORIGINS", "http://localhost:3000").split(",")
        if origin.strip()
    ],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Device-Key"],
)


@app.exception_handler(StarletteHTTPException)
def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
    return errors.response(exc.status_code, exc.detail, exc.headers)


@app.exception_handler(RequestValidationError)
def invalid_request(request: Request, exc: RequestValidationError) -> JSONResponse:
    issues = [
        {"field": ".".join(map(str, error["loc"])), "message": error["msg"]}
        for error in exc.errors()
    ]
    return errors.response(422, issues)


@app.exception_handler(psycopg2.OperationalError)
def database_unavailable(request: Request, exc: Exception) -> JSONResponse:
    return errors.response(503, "Database unavailable")


@app.exception_handler(Exception)
def internal_error(request: Request, exc: Exception) -> JSONResponse:
    return errors.response(500, "Internal server error")


class ModelStatus(BaseModel):
    freshness: quality.FreshnessState


class Health(BaseModel):
    status: Literal["ok"]
    models: ModelStatus


@app.get("/api/health", response_model=Health, responses={503: {"model": errors.ErrorResponse}})
def health():
    try:
        with transaction() as cur:
            cur.execute("SELECT 1")
    except psycopg2.Error:
        return errors.response(503, "Database unavailable")
    return Health(status="ok", models=ModelStatus(freshness=quality.FRESHNESS_STATE))


app.include_router(auth.router, prefix="/api")
app.include_router(users.router, prefix="/api")
app.include_router(dashboard.router, prefix="/api")
app.include_router(shelflife.router, prefix="/api")
app.include_router(forecasts.router, prefix="/api")
app.include_router(geocode.router, prefix="/api")
app.include_router(manage.router, prefix="/api")
app.include_router(telemetry.router, prefix="/api")
app.include_router(simulation.router, prefix="/api")
app.include_router(packet_loss.router, prefix="/api")
app.include_router(quality.router, prefix="/api")
app.include_router(reports.router, prefix="/api")


def openapi():
    if app.openapi_schema is None:
        document = default_openapi()
        schema = telemetry.Telemetry.model_json_schema(ref_template="#/components/schemas/{model}")
        components = document.setdefault("components", {}).setdefault("schemas", {})
        components.update(schema.pop("$defs", {}))
        components["Telemetry"] = schema
        error_content = {"application/json": {"schema": {"$ref": "#/components/schemas/ErrorResponse"}}}
        for operations in document["paths"].values():
            for operation in operations.values():
                for status, response in operation["responses"].items():
                    if status.isdigit() and 400 <= int(status) <= 599:
                        response.setdefault("content", error_content)
    return app.openapi_schema


default_openapi = app.openapi
app.openapi = openapi
