"""Akses basis data umur simpan (issue #66). Pengiriman difilter ``tenant_id``."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone

from services.alerting.timeline import simulation_time

from .kinetics import KineticParams
from .state import ShelfLifeState, compute_state

SQL_SHIPMENT = """
SELECT s.id, s.device_id, s.status, s.started_at,
       p.ea_j_per_mol, p.t_ref_k, p.shelf_life_ref_h
FROM shipments s
JOIN products p ON p.id = s.product_id AND p.tenant_id = s.tenant_id
WHERE s.id = %s AND s.tenant_id = %s
"""

# Pengiriman aktif yang punya pembacaan lebih baru daripada keadaan tersimpan.
SQL_STALE_SHIPMENTS = """
SELECT s.id, s.tenant_id
FROM shipments s
LEFT JOIN shelf_life_states st ON st.shipment_id = s.id
WHERE s.status = 'active'
    AND EXISTS (
        SELECT 1 FROM readings r
        WHERE r.device_id = s.device_id AND r.shipment_id = s.id
            AND (st.updated_at IS NULL OR r.ts > st.updated_at)
    )
"""

SQL_READINGS = """
SELECT ts, temp_c, time_scale FROM readings
WHERE device_id = %s AND shipment_id = %s
ORDER BY ts
"""

SQL_UPSERT = """
INSERT INTO shelf_life_states
    (shipment_id, updated_at, accumulated_decay, remaining_pct, projected_pct_60m, mkt_c)
VALUES (%s, %s, %s, %s, %s, %s)
ON CONFLICT (shipment_id) DO UPDATE SET
    updated_at = EXCLUDED.updated_at,
    accumulated_decay = EXCLUDED.accumulated_decay,
    remaining_pct = EXCLUDED.remaining_pct,
    projected_pct_60m = EXCLUDED.projected_pct_60m,
    mkt_c = EXCLUDED.mkt_c
"""

FORECAST_HISTORY = timedelta(hours=6)
FRESH = timedelta(minutes=25)


def load_state(
    cur, shipment_id: str, tenant_id: str, model=None, now: datetime | None = None
) -> tuple[bool, ShelfLifeState | None]:
    """``(ditemukan, keadaan)`` satu pengiriman milik tenant.

    ``cur`` adalah kursor biasa (baris berupa tuple). Proyeksi hanya dihitung
    untuk pengiriman aktif dengan pembacaan segar dan model yang tersedia.
    """
    cur.execute(SQL_SHIPMENT, (shipment_id, tenant_id))
    row = cur.fetchone()
    if row is None:
        return False, None
    _, device_id, status, started_at, ea, t_ref, shelf_life = row
    params = KineticParams(float(ea), float(t_ref), float(shelf_life))
    cur.execute(SQL_READINGS, (device_id, shipment_id))
    rows = cur.fetchall()
    readings = [(ts, float(temp)) for ts, temp, _ in rows]
    time_scales = {ts: float(scale) for ts, _, scale in rows if scale != 1.0}

    forecast: list[dict] = []
    now = now or datetime.now(timezone.utc)
    if model is not None and status == "active" and readings:
        anchor, _, scale = rows[-1]
        if (now - anchor) * scale <= FRESH:
            same_clock = [(ts, float(temp)) for ts, temp, speed in rows if speed == scale]
            first = same_clock[0][0]
            first_hour = [temp for ts, temp in same_clock if ts - first <= timedelta(hours=1) / scale]
            recent = [(simulation_time(ts, anchor, scale), temp) for ts, temp in same_clock
                      if ts >= anchor - FORECAST_HISTORY / scale]
            model_start = simulation_time(first, anchor, scale) if scale > 1.0 else started_at
            forecast = model.forecast(recent, started_at=model_start, start_temp_c=min(first_hour))
    return True, compute_state(readings, params, forecast, time_scales=time_scales)


def refresh_active(conn, model=None, now: datetime | None = None) -> int:
    """Perbarui ``shelf_life_states`` untuk pengiriman aktif yang punya data baru."""
    with conn.cursor() as cur:
        cur.execute(SQL_STALE_SHIPMENTS)
        stale = cur.fetchall()
        updated = 0
        for shipment_id, tenant_id in stale:
            _, state = load_state(cur, shipment_id, tenant_id, model, now)
            if state is None:
                continue
            cur.execute(
                SQL_UPSERT,
                (
                    shipment_id,
                    state.updated_at,
                    state.accumulated_decay,
                    state.remaining_pct,
                    state.projected_pct_60m,
                    state.mkt_c,
                ),
            )
            updated += 1
    return updated
