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

    def test_waktu_tanpa_zona_ditolak(self):
        with self.assertRaises(ValueError):
            self.model.forecast([(datetime(2026, 12, 4, 1, 0), 2.0)])

    def test_sama_dengan_fitur_pelatihan(self):
        readings = _readings(40)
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


if __name__ == "__main__":
    unittest.main()
