"""Pemindaian peringatan: ambang suhu (#48) dan perangkat offline (#49).

Satu pemindaian memeriksa seluruh pengiriman aktif, lalu menulis peringatan baru
yang lolos peredaman. Fungsi di sini menjadi isi ``fn_alerting`` ketika Azure
Functions aktif (issue #26); pemisahan ini membuat logikanya dapat dijalankan dan
diuji tanpa Azure.
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from itertools import groupby
from statistics import median

from .anomaly import FORECAST_FRESH, load_config, predicted_excursion, residual_detections
from .repository import ActiveShipment, AlertRepository
from .rules import (
    DOOR_COOLDOWN,
    KIND_DOOR_OPEN,
    KIND_OFFLINE,
    KIND_PREDICTED,
    PREDICTED_COOLDOWN,
    RESIDUAL_COOLDOWN,
    RESIDUAL_FAILURE_MARKER,
    AlertDraft,
    evaluate_offline,
    evaluate_threshold,
)

from .timeline import simulation_time, wall_time

logger = logging.getLogger(__name__)

HISTORY = timedelta(hours=6)
"""Riwayat yang dinilai detektor anomali pada tiap pemindaian."""

MIN_SAMPLING = timedelta(minutes=1)
"""Perangkat nyata mengirim tiap 5 atau 10 menit. Rangkaian yang jauh lebih rapat
tanpa skala waktu adalah sisa simulasi dan tidak dinilai."""


@dataclass
class ScanResult:
    """Ringkasan satu pemindaian."""

    threshold_alerts: int = 0
    offline_alerts: int = 0
    resolved_offline: int = 0
    devices_checked: int = 0
    door_alerts: int = 0
    residual_alerts: int = 0
    predicted_alerts: int = 0
    messages: list[str] = field(default_factory=list)

    def as_dict(self) -> dict:
        return {
            "perangkat_diperiksa": self.devices_checked,
            "peringatan_ambang_suhu": self.threshold_alerts,
            "peringatan_perangkat_offline": self.offline_alerts,
            "peringatan_offline_ditutup": self.resolved_offline,
            "kejadian_pintu_dibuka": self.door_alerts,
            "peringatan_residual": self.residual_alerts,
            "peringatan_prediksi": self.predicted_alerts,
            "pesan": self.messages,
        }


def scan_thresholds(
    repo: AlertRepository, result: ScanResult, time_scale: Callable[[str], float] | None = None,
) -> None:
    """Membandingkan pembacaan terbaru tiap perangkat dengan ambang produknya."""
    for reading in repo.latest_readings():
        result.devices_checked += 1
        scale = max(reading.time_scale, time_scale(str(reading.device_id)) if time_scale else 1.0)
        draft = evaluate_threshold(
            temp_c=reading.temp_c,
            ts=reading.ts,
            thresholds=reading.thresholds,
            device_label=reading.device_label,
            last_alert=repo.last_threshold_alert(reading.tenant_id, reading.device_id),
            time_scale=scale,
        )
        if draft is None:
            continue
        repo.insert_alert(reading.tenant_id, reading.device_id, reading.shipment_id, draft)
        result.threshold_alerts += 1
        result.messages.append(f"[{draft.severity}] {draft.message}")


def scan_offline(
    repo: AlertRepository, result: ScanResult, now: datetime,
    time_scale: Callable[[str], float] | None = None,
) -> None:
    """Mencari perangkat dengan pengiriman aktif yang berhenti mengirim."""
    for device in repo.active_devices():
        last_alert = repo.last_alert_at(device.tenant_id, device.device_id, KIND_OFFLINE)
        draft = evaluate_offline(
            last_seen_at=device.last_seen_at,
            now=now,
            device_label=device.device_label,
            link_type=device.link_type,
            last_alert_at=last_alert,
            time_scale=time_scale(str(device.device_id)) if time_scale else 1.0,
        )
        if draft is None:
            continue
        repo.insert_alert(device.tenant_id, device.device_id, device.shipment_id, draft)
        result.offline_alerts += 1
        result.messages.append(f"[{draft.severity}] {draft.message}")


@lru_cache(maxsize=1)
def forecast_model():
    """Model prediksi dimuat sekali; None bila dependensi atau artefaknya tidak ada."""
    try:
        from ml.forecast.predict import ForecastModel

        return ForecastModel()
    except (ImportError, OSError, ValueError):
        logger.warning("Model prediksi tidak tersedia; deteksi anomali dilewati", exc_info=True)
        return None


def _publish_residual(
    repo: AlertRepository, shipment: ActiveShipment, draft: AlertDraft, anchor: datetime, scale: float,
) -> None:
    translated = replace(
        draft,
        raised_at=wall_time(draft.raised_at, anchor, scale),
        resolved_at=wall_time(draft.resolved_at, anchor, scale) if draft.resolved_at else None,
    )
    repo.insert_alert(shipment.tenant_id, shipment.device_id, shipment.shipment_id, translated)


def _scan_residuals(repo, result, shipment: ActiveShipment, model, config) -> None:
    anchor = shipment.last_reading_at
    scale = shipment.time_scale
    raw = repo.shipment_readings(shipment, anchor - HISTORY / scale)
    if not raw:
        return
    recent = raw[-6:]
    intervals = [right[0] - left[0] for left, right in zip(recent, recent[1:])]
    if scale == 1.0 and intervals and median(intervals) < MIN_SAMPLING:
        return

    started_at, cold_since, start_temp_c = shipment.started_at, shipment.cold_since, shipment.start_temp_c
    if scale > 1.0:
        # Keep temperatures from previous real telemetry out of the demo clock.
        started_at = raw[0][0]
        cold_since = next((ts for ts, temp_c in raw if temp_c <= shipment.thresholds.temp_max_c), None)
        start_temp_c = min(temp_c for ts, temp_c in raw if ts - started_at <= timedelta(hours=1) / scale)
    readings = [(simulation_time(ts, anchor, scale), value) for ts, value in raw]
    detections = residual_detections(
        readings, model, config, shipment.device_label,
        started_at=simulation_time(started_at, anchor, scale),
        start_temp_c=start_temp_c,
        cold_since=simulation_time(cold_since, anchor, scale) if cold_since else None,
    )
    for detection in detections:
        draft = detection.draft
        door = draft.kind == KIND_DOOR_OPEN
        last = repo.last_alert_at(
            shipment.tenant_id, shipment.device_id, draft.kind,
            containing=None if door else RESIDUAL_FAILURE_MARKER,
        )
        cooldown = DOOR_COOLDOWN if door else RESIDUAL_COOLDOWN
        if last is not None:
            previous = simulation_time(last, anchor, scale)
            if previous >= detection.started_at or draft.raised_at - previous < cooldown:
                continue
        _publish_residual(repo, shipment, draft, anchor, scale)
        if door:
            result.door_alerts += 1
        else:
            result.residual_alerts += 1
        result.messages.append(f"[{draft.severity}] {draft.message}")


def _scan_prediction(repo, result, shipment: ActiveShipment, now: datetime) -> None:
    groups = [(issued, list(rows)) for issued, rows in groupby(
        repo.recent_forecasts(shipment, now), key=lambda row: row["issued_at"],
    )]
    if not groups:
        return
    issued, latest = groups[0]
    scale = shipment.time_scale
    if (now - issued) * scale > FORECAST_FRESH:
        return

    thresholds = shipment.thresholds
    if len(groups) == 2 and all(
        thresholds.deviation_c(row["predicted_c"]) == 0 for _, rows in groups for row in rows
    ):
        repo.resolve_predictions(shipment, groups[1][0], issued)

    predicted = predicted_excursion(latest, shipment.latest_temp_c, thresholds, shipment.device_label)
    if predicted is None:
        return
    last = repo.last_alert_at(shipment.tenant_id, shipment.device_id, KIND_PREDICTED)
    if last is None or (issued - last) * scale >= PREDICTED_COOLDOWN:
        repo.insert_alert(shipment.tenant_id, shipment.device_id, shipment.shipment_id, predicted)
        result.predicted_alerts += 1
        result.messages.append(f"[{predicted.severity}] {predicted.message}")


def scan_anomalies(repo: AlertRepository, result: ScanResult, now: datetime, model) -> None:
    config = load_config() if model is not None else None
    for shipment in repo.active_shipments():
        if shipment.last_reading_at is None:
            continue
        _scan_prediction(repo, result, shipment, now)
        if model is not None:
            try:
                _scan_residuals(repo, result, shipment, model, config)
            except Exception:  # noqa: BLE001 - one bad model input must not block the other shipments
                logger.exception("Deteksi anomali gagal untuk perangkat %s", shipment.device_id)


def scan(
    conn, now: datetime | None = None, time_scale: Callable[[str], float] | None = None,
) -> ScanResult:
    """Menjalankan seluruh pemeriksaan peringatan satu kali."""
    now = now or datetime.now(timezone.utc)
    repo = AlertRepository(conn)
    result = ScanResult()
    result.resolved_offline = repo.resolve_recovered_offline()
    scan_thresholds(repo, result, time_scale)
    scan_offline(repo, result, now, time_scale)
    scan_anomalies(repo, result, now, forecast_model())
    return result
