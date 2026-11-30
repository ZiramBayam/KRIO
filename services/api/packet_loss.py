"""Compute sequence gaps in measurement order, including recovered backlog."""

from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from services.emulator.network import LORA_SEQ_MODULUS

from .auth import Authenticated
from .db import transaction

router = APIRouter()


def missing_packets(previous, current, sample_count, link):
    distance = current - previous
    if link == "lora" and 0 <= previous < LORA_SEQ_MODULUS and 0 <= current < LORA_SEQ_MODULUS:
        distance %= LORA_SEQ_MODULUS
        if distance > LORA_SEQ_MODULUS // 2:
            return 0  # backwards jump, e.g. the device rebooted
    return max(0, distance - sample_count)


class PacketLoss(BaseModel):
    device_id: UUID
    day: date
    missing_packets: int


@router.get("/devices/{device_id}/packet-loss")
def daily(device_id: UUID, day: date, user: Authenticated) -> PacketLoss:
    if day == date.max:
        raise HTTPException(422, "Day is outside the supported range")
    start = datetime.combine(day, time.min, tzinfo=timezone.utc)
    end = start + timedelta(days=1)
    key = str(device_id)
    with transaction() as cur:
        cur.execute("SELECT link_type FROM devices WHERE id = %s AND tenant_id = %s",
                    (key, str(user.tenant_id)))
        device = cur.fetchone()
        if not device:
            raise HTTPException(404, "Device not found")
        cur.execute("""
            SELECT ts, seq, sample_count FROM (
                (SELECT ts, seq, sample_count FROM readings
                 WHERE device_id = %s AND NOT simulated AND ts < %s ORDER BY ts DESC LIMIT 1)
                UNION ALL
                (SELECT ts, seq, sample_count FROM readings
                 WHERE device_id = %s AND NOT simulated AND ts >= %s AND ts < %s)
            ) AS ordered ORDER BY ts
            """, (key, start, key, start, end))
        rows = cur.fetchall()
    count = sum(missing_packets(a["seq"], b["seq"], b["sample_count"], device["link_type"])
                for a, b in zip(rows, rows[1:]))
    return PacketLoss(device_id=device_id, day=day, missing_packets=count)
