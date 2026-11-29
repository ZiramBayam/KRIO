import unittest

import pandas as pd

from ml.calibration.residual_forecast import (
    PRD_DEFAULT,
    choose,
    evaluate_grid,
    persistence_residuals,
)
from ml.eda.dataset_b import AnomalyWindow


class PersistenceTest(unittest.TestCase):
    def test_residual_terhadap_nilai_30_menit_lalu(self):
        series = pd.DataFrame(
            {"timestamp": pd.date_range("2014-01-01", periods=8, freq="5min"), "value": [32.0] * 7 + [41.0]}
        )
        out = persistence_residuals(series)
        self.assertEqual(len(out), 2)
        self.assertAlmostEqual(out["residual"].iloc[-1], 5.0)


class PilihParameterTest(unittest.TestCase):
    def _row(self, detected, outside, multiplier=3.0):
        return {**PRD_DEFAULT, "multiplier": multiplier, "windows_detected": detected, "critical_outside": outside}

    def test_recall_diutamakan_daripada_alarm_palsu(self):
        rows = [self._row(3, 0), self._row(4, 9)]
        self.assertEqual(choose(rows)["windows_detected"], 4)

    def test_seri_memilih_nilai_terdekat_dengan_prd(self):
        rows = [self._row(4, 2, multiplier=5.0), self._row(4, 2, multiplier=3.5)]
        self.assertEqual(choose(rows)["multiplier"], 3.5)

    def test_lonjakan_berkepanjangan_terdeteksi_pada_window(self):
        times = pd.date_range("2014-01-01", periods=200, freq="5min")
        residual = [0.0] * 100 + [10.0] * 20 + [0.0] * 80
        residuals = pd.DataFrame({"timestamp": times, "residual": residual})
        window = AnomalyWindow(times[95], times[130])
        rows = evaluate_grid(residuals, [window], sigma_c=1.0)
        self.assertTrue(all(row["windows_detected"] == 1 for row in rows))
        self.assertTrue(all(row["critical_outside"] == 0 for row in rows))


if __name__ == "__main__":
    unittest.main()
