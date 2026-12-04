"""Authenticated proxy for the public OpenStreetMap geocoder."""

import json
import os
from collections import OrderedDict
from threading import Lock
from time import monotonic, sleep
from urllib.error import URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from .auth import Authenticated
from .db import transaction

router = APIRouter(prefix="/geocode")
UPSTREAM_LOCK = 847206191
CACHE_TTL = 24 * 60 * 60
CACHE_SIZE = 1024
BUSY = "Geocoding is busy, try again"
UNAVAILABLE = "Geocoding service unavailable"
RESPONSES = {429: {"description": BUSY}, 502: {"description": UNAVAILABLE}}


class Place(BaseModel):
    place_id: int | None = None
    lat: str | None = None
    lon: str | None = None
    display_name: str | None = None
    name: str | None = None
    address: dict[str, str] | None = None


_cache: OrderedDict[tuple, tuple[float, object]] = OrderedDict()
_user_requests: OrderedDict[UUID, list[float]] = OrderedDict()
_lock = Lock()


def _fetch(path: str, params: dict[str, str]):
    contact = os.getenv("KRIO_GEOCODE_CONTACT", "").strip()
    base = os.getenv("KRIO_GEOCODE_BASE_URL", "https://nominatim.openstreetmap.org").rstrip("/")
    request = Request(
        f"{base}/{path}?{urlencode({'format': 'jsonv2', 'addressdetails': '1', **params})}",
        headers={
            "User-Agent": f"KRIO/1.0 ({contact})" if contact else "KRIO/1.0",
            "Accept-Language": "id,en;q=0.7",
        },
    )
    with urlopen(request, timeout=5) as response:
        return json.load(response)


def _lookup(path: str, params: dict[str, str], user_id: UUID):
    now = monotonic()
    key = (path, *params.items())
    with _lock:
        while _user_requests:
            oldest = next(iter(_user_requests.values()))
            if now - oldest[-1] < 60:
                break
            _user_requests.popitem(last=False)
        recent = [seen for seen in _user_requests.get(user_id, []) if now - seen < 60]
        if len(recent) >= 10:
            raise HTTPException(429, BUSY)
        _user_requests[user_id] = [*recent, now]
        _user_requests.move_to_end(user_id)
        cached = _cache.get(key)
        if cached is not None and now < cached[0]:
            _cache.move_to_end(key)
            return cached[1]

    with transaction() as cur:
        # One upstream request across all workers, with at least one second between starts.
        cur.execute("SELECT pg_try_advisory_xact_lock(%s) AS acquired", (UPSTREAM_LOCK,))
        if not cur.fetchone()["acquired"]:
            raise HTTPException(429, BUSY)
        started = monotonic()
        try:
            raw = _fetch(path, params)
            if path == "search":
                if not isinstance(raw, list):
                    raise ValueError("Expected a list of places")
                result = [Place.model_validate(place) for place in raw]
            else:
                result = Place.model_validate(raw)
        except (URLError, OSError, ValueError) as exc:
            raise HTTPException(502, UNAVAILABLE) from exc
        finally:
            sleep(max(0.0, 1.0 - (monotonic() - started)))

        with _lock:
            _cache[key] = (monotonic() + CACHE_TTL, result)
            _cache.move_to_end(key)
            if len(_cache) > CACHE_SIZE:
                _cache.popitem(last=False)
    return result


@router.get("/search", responses=RESPONSES)
def search(user: Authenticated, q: str = Query(min_length=3, max_length=120)) -> list[Place]:
    query = " ".join(q.split()).casefold()
    if len(query) < 3:
        raise HTTPException(422, "Search query must have at least 3 characters")
    return _lookup("search", {"q": query, "countrycodes": "id", "limit": "5"}, user.id)


@router.get("/reverse", responses=RESPONSES)
def reverse(user: Authenticated, lat: float = Query(ge=-90, le=90), lon: float = Query(ge=-180, le=180)) -> Place:
    return _lookup("reverse", {"lat": f"{lat:.6f}", "lon": f"{lon:.6f}", "zoom": "16"}, user.id)
