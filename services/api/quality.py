"""Tenant-scoped shipment photos and single-use public upload links."""

import hashlib
import json
import logging
import os
import secrets
from contextlib import ExitStack
from datetime import datetime
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from threading import Lock
from typing import Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel

from .auth import Authenticated, Writer
from .db import transaction
from .files import private_path, staged_file

router = APIRouter()
logger = logging.getLogger(__name__)
MAX_PHOTO_BYTES = 8 * 1024 * 1024
PHOTO_TYPES = ("image/jpeg", "image/png", "image/webp")
PHOTO_REQUEST = {"requestBody": {"required": True, "content": {
    mime: {"schema": {"type": "string", "format": "binary"}} for mime in PHOTO_TYPES
}}}
NO_CACHE = {"Cache-Control": "private, no-store", "Referrer-Policy": "no-referrer"}
CHECK_COLUMNS = "id, stage, freshness_class, confidence, low_confidence, model_version, created_at"
TOKEN_SELECT = """
SELECT id, tenant_id, shipment_id, expires_at FROM shipment_photo_links
WHERE token = %s AND used_at IS NULL AND expires_at > clock_timestamp()
"""


class QualityCheck(BaseModel):
    id: UUID
    stage: Literal["before", "after"]
    freshness_class: str | None
    confidence: float | None
    low_confidence: bool | None
    model_version: str | None
    created_at: datetime


class PublicLink(BaseModel):
    expires_at: datetime


class PhotoLink(PublicLink):
    token: str
    url: str


def shipment_exists(cur, shipment_id, tenant_id, *, active=False):
    cur.execute("SELECT status FROM shipments WHERE id = %s AND tenant_id = %s FOR SHARE",
                (str(shipment_id), str(tenant_id)))
    row = cur.fetchone()
    if row is None:
        raise HTTPException(404, "Shipment not found")
    if active and row["status"] != "active":
        raise HTTPException(409, "The before photo requires an active shipment")


MODEL_CARD = Path(__file__).resolve().parents[2] / "ml/models/cv/metadata.json"
FreshnessState = Literal["loading", "loaded", "unavailable"]
FRESHNESS_STATE: FreshnessState = "loading"
_MODEL_LOCK = Lock()


def model_path(filename: str) -> Path:
    """Where the cv-eye-v4 ONNX file lives. It is 343 MB, so it is not in git."""
    default = Path(os.getenv("KRIO_DATA_DIR", Path.home() / ".local/share/krio")) / "models" / filename
    return Path(os.getenv("KRIO_FRESHNESS_MODEL", default))


def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


@lru_cache(maxsize=1)
def _load_freshness_model():
    try:
        card = json.loads(MODEL_CARD.read_text(encoding="utf-8"))
        if card["status"] != "dipakai":
            logger.warning("Freshness inference unavailable: model is inactive")
            return None
        path = model_path(card["model_file"])
        if not path.is_file():
            logger.warning("Freshness inference unavailable: %s not found", path)
            return None
        if file_sha256(path) != card["onnx_sha256"]:
            logger.warning("Freshness inference unavailable: %s does not match the model card", path)
            return None
        from ml.cv.final_v4 import FinalFreshnessModel

        return FinalFreshnessModel(path, version=card["model_version"])
    except Exception as exc:  # Model startup errors must leave photo evidence available.
        logger.warning("Freshness inference unavailable (%s)", type(exc).__name__)
        return None


def freshness_model():
    """Load the validated model once per worker and publish its readiness."""
    global FRESHNESS_STATE
    with _MODEL_LOCK:
        model = _load_freshness_model()
        FRESHNESS_STATE = "loaded" if model is not None else "unavailable"
        return model


def prepare_photo(raw):
    from PIL import Image, ImageOps, UnidentifiedImageError

    try:
        with Image.open(BytesIO(raw), formats=["JPEG", "PNG", "WEBP"]) as source:
            if source.width * source.height > 20_000_000:
                raise HTTPException(413, "Photo dimensions exceed 20 megapixels")
            image = ImageOps.exif_transpose(source).convert("RGB")
    except (OSError, ValueError, UnidentifiedImageError, Image.DecompressionBombError):
        raise HTTPException(422, "Upload a valid JPEG, PNG or WebP photo") from None
    image.thumbnail((2400, 2400))
    encoded = BytesIO()
    image.save(encoded, format="JPEG", quality=90)
    model = freshness_model()
    return encoded.getvalue(), model.classify(image) if model else {}


async def read_photo(request):
    if request.headers.get("content-type", "").split(";", 1)[0].lower() not in PHOTO_TYPES:
        raise HTTPException(415, "Upload a JPEG, PNG or WebP photo")
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_PHOTO_BYTES:
            raise HTTPException(413, "Photo exceeds 8 MB")
        raw.extend(chunk)
    return await run_in_threadpool(prepare_photo, raw)


def insert_check(cur, cleanup, tenant, shipment, stage, photo, *, user_id=None, link_id=None):
    check_id = str(uuid4())
    path = f"photos/{shipment}/{check_id}.jpg"
    encoded, result = photo
    cleanup.enter_context(staged_file(path, encoded))
    cur.execute(f"""
        INSERT INTO fish_quality_checks
            (id, tenant_id, shipment_id, stage, photo_url, freshness_class, confidence,
             model_version, low_confidence, upload_channel, uploaded_by, link_id)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        RETURNING {CHECK_COLUMNS}
        """, (check_id, tenant, shipment, stage, path, result.get("freshness_class"),
               result.get("confidence"), result.get("model_version"), result.get("low_confidence"),
               "one_time_link" if link_id else "dashboard", user_id, link_id))
    return cur.fetchone()


@router.get("/shipments/{shipment_id}/quality-checks")
def checks(shipment_id: UUID, user: Authenticated) -> list[QualityCheck]:
    with transaction() as cur:
        shipment_exists(cur, shipment_id, user.tenant_id)
        cur.execute(f"SELECT {CHECK_COLUMNS} FROM fish_quality_checks WHERE shipment_id = %s "
                    "AND tenant_id = %s ORDER BY created_at, id", (str(shipment_id), str(user.tenant_id)))
        return cur.fetchall()


def save_before(shipment_id, user, photo):
    with ExitStack() as cleanup, transaction() as cur:
        shipment_exists(cur, shipment_id, user.tenant_id, active=True)
        return insert_check(cur, cleanup, str(user.tenant_id), str(shipment_id), "before", photo,
                            user_id=str(user.id))


@router.post("/shipments/{shipment_id}/quality-checks", status_code=201, openapi_extra=PHOTO_REQUEST)
async def upload_before(shipment_id: UUID, user: Writer, request: Request) -> QualityCheck:
    return await run_in_threadpool(save_before, shipment_id, user, await read_photo(request))


@router.get("/shipments/{shipment_id}/quality-checks/{check_id}/photo", response_class=FileResponse,
            responses={200: {"content": {"image/jpeg": {"schema": {"type": "string", "format": "binary"}}}}})
def photo(shipment_id: UUID, check_id: UUID, user: Authenticated):
    with transaction() as cur:
        cur.execute("SELECT photo_url FROM fish_quality_checks WHERE id = %s AND shipment_id = %s AND tenant_id = %s",
                    (str(check_id), str(shipment_id), str(user.tenant_id)))
        row = cur.fetchone()
    if row is None or not (path := private_path(row["photo_url"])).is_file():
        raise HTTPException(404, "Photo not found")
    return FileResponse(path, media_type="image/jpeg", headers=NO_CACHE)


def token_key(token):
    if len(token) != 43:
        raise HTTPException(404, "Photo link unavailable")
    return hashlib.sha256(token.encode()).hexdigest()


@router.post("/shipments/{shipment_id}/photo-links", status_code=201)
def create_link(shipment_id: UUID, user: Writer, response: Response) -> PhotoLink:
    response.headers.update(NO_CACHE)
    token = secrets.token_urlsafe(32)
    with transaction() as cur:
        shipment_exists(cur, shipment_id, user.tenant_id)
        cur.execute("INSERT INTO shipment_photo_links (tenant_id, shipment_id, token, created_by) "
                    "VALUES (%s, %s, %s, %s) RETURNING expires_at",
                    (str(user.tenant_id), str(shipment_id), token_key(token), str(user.id)))
        return PhotoLink(token=token, url=f"/foto/#{token}", expires_at=cur.fetchone()["expires_at"])


@router.get("/public/photo-links/{token}")
def public_link(token: str, response: Response) -> PublicLink:
    with transaction() as cur:
        cur.execute(TOKEN_SELECT, (token_key(token),))
        link = cur.fetchone()
    if link is None:
        raise HTTPException(404, "Photo link unavailable")
    response.headers.update(NO_CACHE)
    return PublicLink(expires_at=link["expires_at"])


def save_after(key, photo):
    with ExitStack() as cleanup, transaction() as cur:
        cur.execute("""
            UPDATE shipment_photo_links SET used_at = statement_timestamp()
            WHERE token = %s AND used_at IS NULL AND expires_at > statement_timestamp()
            RETURNING id, tenant_id, shipment_id
            """, (key,))
        link = cur.fetchone()
        if link is None:
            raise HTTPException(404, "Photo link unavailable")
        insert_check(cur, cleanup, link["tenant_id"], link["shipment_id"], "after", photo, link_id=link["id"])


@router.post("/public/photo-links/{token}/upload", status_code=204, openapi_extra=PHOTO_REQUEST)
async def upload_after(token: str, request: Request) -> None:
    key = token_key(token)
    await run_in_threadpool(check_available, key)
    await run_in_threadpool(save_after, key, await read_photo(request))


def check_available(key):
    with transaction() as cur:
        cur.execute(TOKEN_SELECT, (key,))
        if not cur.fetchone():
            raise HTTPException(404, "Photo link unavailable")
