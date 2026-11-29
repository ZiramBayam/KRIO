import json
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from alerting.anomaly import load_config, predicted_excursion, residual_detections
from alerting.rules import KIND_DOOR_OPEN, KIND_PREDICTED, KIND_THRESHOLD, ThresholdRange

START = datetime(2026, 12, 1, tzinfo=timezone.utc)
FRIDGE = ThresholdRange(0.0, 4.0)


def at(minutes):
    return START + timedelta(minutes=minutes)


class FakeModel:
    def __init__(self, residual=(), forecast=()):
        self._residual = [(at(m), value, "lgbm-forecast-v1") for m, value in residual]
        self._forecast = list(forecast)

    def residuals(self, readings, **_):
        return self._residual

    def forecast(self, readings, **_):
        return self._forecast


def detect(residual, cold_since=START):
    return residual_detections([], FakeModel(residual), load_config(), "Boks", START, 2.0, cold_since)


class ResidualTest(unittest.TestCase):
    def test_simpangan_panjang_menjadi_kegagalan_kritis(self):
        found = detect([(m, 5.0) for m in range(30, 55, 5)])
        self.assertEqual([d.draft.kind for d in found], [KIND_THRESHOLD])
        self.assertEqual(found[0].draft.severity, "critical")
        self.assertIsNone(found[0].draft.resolved_at)
        self.assertIn("lgbm-forecast-v1", found[0].draft.message)

    def test_lonjakan_singkat_menjadi_pintu_dibuka_yang_langsung_selesai(self):
        found = detect([(30, 0.0), (35, 5.0), (40, 5.0), (45, 0.0)])
        self.assertEqual([d.draft.kind for d in found], [KIND_DOOR_OPEN])
        self.assertEqual(found[0].draft.severity, "info")
        self.assertEqual(found[0].draft.resolved_at, at(45))

    def test_kejadian_lama_tidak_diterbitkan_lagi(self):
        series = [(30, 0.0), (35, 5.0), (40, 0.0)] + [(m, 0.0) for m in range(45, 120, 5)]
        self.assertEqual(detect(series), [])

    def test_boks_belum_pernah_dingin_tidak_dinilai(self):
        self.assertEqual(detect([(m, 9.0) for m in range(30, 60, 5)], cold_since=None), [])

    def test_residual_selama_pendinginan_diabaikan(self):
        series = [(m, 9.0) for m in range(30, 60, 5)]
        self.assertEqual(detect(series, cold_since=at(60)), [])


class PrediksiTest(unittest.TestCase):
    def _forecast(self, value):
        return [
            {
                "issued_at": at(0),
                "target_ts": at(30),
                "horizon_min": 30,
                "predicted_c": value,
                "model_version": "lgbm-forecast-v1",
            }
        ]

    def _run(self, current, predicted):
        model = FakeModel(forecast=self._forecast(predicted))
        return predicted_excursion([(at(0), current)], model, FRIDGE, "Boks", START, 2.0)

    def test_prediksi_melewati_batas(self):
        draft = self._run(3.5, 4.6)
        self.assertEqual(draft.kind, KIND_PREDICTED)
        self.assertEqual(draft.predicted_for, at(30))
        self.assertIn("lgbm-forecast-v1", draft.message)

    def test_prediksi_aman_tanpa_peringatan(self):
        self.assertIsNone(self._run(2.0, 2.4))

    def test_suhu_yang_sudah_melanggar_ditangani_peringatan_ambang(self):
        self.assertIsNone(self._run(5.0, 6.0))


class KonfigurasiTest(unittest.TestCase):
    def test_ambang_dapat_diganti(self):
        raw = {
            "horizon_min": 30,
            "sigma_c": 1.0,
            "cusum_k_c": 0.5,
            "excursion_sigma_multiplier": 2.0,
            "door_open_max_minutes": 10,
            "cooling_failure_min_minutes": 30,
        }
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "c.json")
            path.write_text(json.dumps(raw))
            self.assertEqual(load_config(path).params.excursion_threshold_c, 2.0)


if __name__ == "__main__":
    unittest.main()
