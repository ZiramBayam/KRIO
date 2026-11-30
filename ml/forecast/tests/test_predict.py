import unittest
from datetime import datetime, timedelta, timezone

import pandas as pd

from ml.forecast.features import build_features
from ml.forecast.predict import PERSISTENCE_VERSION, ForecastModel

START = datetime(2026, 12, 4, 1, 0, tzinfo=timezone.utc)


def _readings(n, step_min=5, temp=2.0):
    return [(START + timedelta(minutes=step_min * i), temp + 0.05 * i) for i in range(n)]


class ForecastTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.model = ForecastModel()

    def test_dua_horizon_dengan_model_version(self):
        rows = self.model.forecast(_readings(30), started_at=START)
        self.assertEqual([r["horizon_min"] for r in rows], [30, 60])
        for row in rows:
            self.assertEqual(row["issued_at"], START + timedelta(minutes=145))
            self.assertEqual(row["target_ts"] - row["issued_at"], timedelta(minutes=row["horizon_min"]))
            self.assertEqual(
                row["model_version"],
                self.model.metadata["horizons"][str(row["horizon_min"])]["model_version"],
            )
            self.assertTrue(-5 < row["predicted_c"] < 15)

    def test_riwayat_pendek_memakai_persistence(self):
        rows = self.model.forecast(_readings(4))
        self.assertEqual({r["model_version"] for r in rows}, {PERSISTENCE_VERSION})
        self.assertEqual(rows[0]["predicted_c"], 2.15)

    def test_bacaan_basi_tidak_diprediksi(self):
        late = START + timedelta(hours=5)
        self.assertEqual(self.model.forecast(_readings(30), issued_at=late), [])

    def test_bacaan_setelah_issued_at_diabaikan(self):
        issued = START + timedelta(minutes=145)
        future = _readings(30) + [(issued + timedelta(minutes=5), 40.0)]
        self.assertEqual(
            self.model.forecast(future, started_at=START, issued_at=issued),
            self.model.forecast(_readings(30), started_at=START, issued_at=issued),
        )

    def test_boks_dingin_tidak_diprediksi_seperti_prapendinginan(self):
        readings = [(START + timedelta(minutes=5 * i), 2.3) for i in range(30)]
        for row in self.model.forecast(readings, started_at=START):
            self.assertAlmostEqual(row["predicted_c"], 2.3, delta=0.25)

    def test_suhu_awal_menentukan_perlakuan_waktu_sejak_mulai(self):
        readings = [(START + timedelta(minutes=5 * i), 2.3) for i in range(30)]
        warm = self.model.forecast(readings, started_at=START, start_temp_c=25.0)
        cold = self.model.forecast(readings, started_at=START, start_temp_c=2.0)
        self.assertLess(warm[0]["predicted_c"], cold[0]["predicted_c"])

    def test_waktu_tanpa_zona_ditolak(self):
        with self.assertRaises(ValueError):
            self.model.forecast([(datetime(2026, 12, 4, 1, 0), 2.0)])

    def test_sama_dengan_fitur_pelatihan(self):
        readings = _readings(40, temp=20.0)
        rows = self.model.forecast(readings, started_at=START)
        local = [t.astimezone(self.model.timezone).replace(tzinfo=None) for t, _ in readings]
        grid = pd.DataFrame(
            {
                "shipment": 1,
                "sensor": "x",
                "position_longitudinal": None,
                "position_vertical": None,
                "timestamp": pd.to_datetime(local),
                "temp_c": [v for _, v in readings],
                "excursion": False,
            }
        )
        last = build_features(grid).iloc[[-1]]
        spec = self.model.metadata["horizons"]["60"]
        booster = self.model._boosters[60]
        expected = last["temp_c"].iloc[0] + booster.predict(last[spec["features"]])[0]
        self.assertAlmostEqual(rows[1]["predicted_c"], expected, places=3)

    def test_residual_sama_dengan_prediksi_yang_diterbitkan_sebelumnya(self):
        readings = _readings(40)
        residuals = self.model.residuals(readings, started_at=START)
        at, residual, version = residuals[-1]
        issued = at - timedelta(minutes=30)
        row = self.model.forecast(readings, started_at=START, issued_at=issued)[0]
        self.assertEqual(at, readings[-1][0])
        self.assertEqual(version, row["model_version"])
        self.assertAlmostEqual(residual, readings[-1][1] - row["predicted_c"], places=2)

    def test_residual_awal_memakai_persistence(self):
        residuals = self.model.residuals(_readings(12))
        self.assertEqual(residuals[0][0], START + timedelta(minutes=30))
        self.assertEqual(residuals[0][2], PERSISTENCE_VERSION)

    def test_riwayat_lebih_pendek_dari_horizon_tanpa_residual(self):
        self.assertEqual(self.model.residuals(_readings(5)), [])


if __name__ == "__main__":
    unittest.main()
