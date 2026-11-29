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
from statistics import median

from .anomaly import load_config, predicted_excursion, residual_detections
from .repository import ActiveShipment, AlertRepository
from .rules import (
    DOOR_COOLDOWN,
    KIND_DOOR_OPEN,
    KIND_OFFLINE,
    KIND_PREDICTED,
    KIND_THRESHOLD,
    PREDICTED_COOLDOWN,
    RESIDUAL_COOLDOWN,
    RESIDUAL_FAILURE_MARKER,
    AlertDraft,
    evaluate_offline,
    evaluate_threshold,
)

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


def scan_thresholds(repo: AlertRepository, result: ScanResult) -> None:
    """Membandingkan pembacaan terbaru tiap perangkat dengan ambang produknya."""
    for reading in repo.latest_readings():
        result.devices_checked += 1
        last_alert = repo.last_alert_at(
            reading.tenant_id, reading.device_id, KIND_THRESHOLD, excluding=RESIDUAL_FAILURE_MARKER
        )
        draft = evaluate_threshold(
            temp_c=reading.temp_c,
            ts=reading.ts,
            thresholds=reading.thresholds,
            device_label=reading.device_label,
            last_alert_at=last_alert,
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


def _simulated(now: datetime, value: datetime | None, scale: float) -> datetime | None:
    """Waktu nyata ke waktu simulasi (identitas bila ``scale`` = 1)."""
    return None if value is None else now - (now - value) * scale


def _real(now: datetime, value: datetime | None, scale: float) -> datetime | None:
    return None if value is None else now - (now - value) / scale


def _publish(
    repo: AlertRepository, shipment: ActiveShipment, draft: AlertDraft, now: datetime, scale: float
) -> None:
    repo.insert_alert(
        shipment.tenant_id,
        shipment.device_id,
        shipment.shipment_id,
        replace(
            draft,
            raised_at=_real(now, draft.raised_at, scale),
            resolved_at=_real(now, draft.resolved_at, scale),
            predicted_for=_real(now, draft.predicted_for, scale),
        ),
    )


def scan_anomalies(
    repo: AlertRepository, result: ScanResult, now: datetime, model,
    time_scale: Callable[[str], float] | None = None,
) -> None:
    """Kejadian residual (#62) dan prediksi keluar batas untuk tiap pengiriman aktif."""
    config = load_config()
    for shipment in repo.active_shipments():
        if shipment.last_reading_at is None:
            continue
        scale = time_scale(str(shipment.device_id)) if time_scale else 1.0
        since = shipment.last_reading_at - HISTORY / scale
        raw = repo.shipment_readings(shipment.device_id, shipment.shipment_id, since)
        recent = [b[0] - a[0] for a, b in zip(raw[-6:], raw[-5:])]
        if scale == 1.0 and recent and median(recent) < MIN_SAMPLING:
            continue
        readings = [(_simulated(now, ts, scale), value) for ts, value in raw]
        context = {
            "started_at": _simulated(now, shipment.started_at, scale),
            "start_temp_c": shipment.start_temp_c,
        }
        try:
            detections = residual_detections(
                readings, model, config, shipment.device_label,
                cold_since=_simulated(now, shipment.cold_since, scale), **context,
            )
            # Peringatan dini hanya untuk data yang masih segar.
            fresh = (now - shipment.last_reading_at) * scale <= timedelta(minutes=25)
            predicted = (
                predicted_excursion(readings, model, shipment.thresholds, shipment.device_label, **context)
                if fresh else None
            )
        except Exception:  # noqa: BLE001 - satu perangkat tidak boleh menggagalkan pemindaian
            logger.exception("Deteksi anomali gagal untuk perangkat %s", shipment.device_id)
            continue

        for detection in detections:
            draft = detection.draft
            door = draft.kind == KIND_DOOR_OPEN
            last = _simulated(now, repo.last_alert_at(
                shipment.tenant_id, shipment.device_id, draft.kind,
                containing=None if door else RESIDUAL_FAILURE_MARKER,
            ), scale)
            cooldown = DOOR_COOLDOWN if door else RESIDUAL_COOLDOWN
            if last is not None and (
                last >= detection.started_at or draft.raised_at - last < cooldown
            ):
                continue
            _publish(repo, shipment, draft, now, scale)
            if door:
                result.door_alerts += 1
            else:
                result.residual_alerts += 1
            result.messages.append(f"[{draft.severity}] {draft.message}")

        if predicted is not None:
            last = _simulated(now, repo.last_alert_at(
                shipment.tenant_id, shipment.device_id, KIND_PREDICTED
            ), scale)
            if last is None or predicted.raised_at - last >= PREDICTED_COOLDOWN:
                _publish(repo, shipment, predicted, now, scale)
                result.predicted_alerts += 1
                result.messages.append(f"[{predicted.severity}] {predicted.message}")


def scan(
    conn, now: datetime | None = None, time_scale: Callable[[str], float] | None = None,
) -> ScanResult:
    """Menjalankan seluruh pemeriksaan peringatan satu kali."""
    now = now or datetime.now(timezone.utc)
    repo = AlertRepository(conn)
    result = ScanResult()
    result.resolved_offline = repo.resolve_recovered_offline()
    scan_thresholds(repo, result)
    scan_offline(repo, result, now, time_scale)
    model = forecast_model()
    if model is not None:
        scan_anomalies(repo, result, now, model, time_scale)
    return result
