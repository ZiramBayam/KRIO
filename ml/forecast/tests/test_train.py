import unittest

import numpy as np
import pandas as pd

from ml.forecast.baselines import newton_sensor
from ml.forecast.metrics import evaluate, mae, rmse
from ml.forecast.train import MODEL_VERSION, NEWTON_VERSION, PERSISTENCE_VERSION, choose_version


def _cooling(n=40, ambient=2.0, start=20.0, k=0.03):
    minutes = np.arange(n) * 5
    return pd.Series(ambient + (start - ambient) * np.exp(-k * minutes))


class NewtonTest(unittest.TestCase):
    def test_peluruhan_eksponensial_diekstrapolasi_tepat(self):
        temp = _cooling(n=40)
        full = _cooling(n=60)
        prediction = newton_sensor(temp, window_min=60, horizon_min=30)
        self.assertAlmostEqual(prediction.iloc[-1], full.iloc[39 + 6], places=6)

    def test_suhu_konstan_memakai_persistence(self):
        temp = pd.Series([3.0] * 30)
        self.assertEqual(newton_sensor(temp, 60, 60).iloc[-1], 3.0)

    def test_riwayat_kurang_memakai_persistence(self):
        temp = _cooling(n=3)
        self.assertEqual(newton_sensor(temp, 60, 30).iloc[-1], temp.iloc[-1])


class MetrikTest(unittest.TestCase):
    def test_mae_dan_rmse(self):
        self.assertEqual(mae([1, 2], [2, 4]), 1.5)
        self.assertAlmostEqual(rmse([1, 2], [2, 4]), np.sqrt(2.5))

    def test_segmen_excursion_dipisah(self):
        rows = pd.DataFrame(
            {
                "target_30m": [1.0, 6.0],
                "in_excursion_30m": [False, True],
                "phase": ["cold_chain", "cold_chain"],
            }
        )
        report = evaluate(rows, np.array([1.0, 4.0]), 30)
        self.assertEqual(report["excursion"]["mae"], 2.0)
        self.assertEqual(report["rantai dingin stabil"]["mae"], 0.0)
        self.assertIsNone(report["prapendinginan"]["mae"])


class KeputusanModelTest(unittest.TestCase):
    def test_model_dipakai_bila_mengalahkan_keduanya(self):
        scores = {MODEL_VERSION: 0.1, PERSISTENCE_VERSION: 0.2, NEWTON_VERSION: 0.3}
        self.assertEqual(choose_version(scores), MODEL_VERSION)

    def test_kalah_dari_satu_baseline_memakai_baseline_terbaik(self):
        scores = {MODEL_VERSION: 0.25, PERSISTENCE_VERSION: 0.2, NEWTON_VERSION: 0.3}
        self.assertEqual(choose_version(scores), PERSISTENCE_VERSION)


if __name__ == "__main__":
    unittest.main()
