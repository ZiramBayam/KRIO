import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd
from PIL import Image

from ml.cv import preprocess
from ml.cv.baselines import HsvClassifier, hsv_features, majority
from ml.cv.dataset import class_weights, load_dafif
from ml.cv.metrics import (
    choose_threshold,
    expected_calibration_error,
    fit_temperature,
    softmax,
    summarize,
)
from ml.cv.selection import combine_summaries, passes, select_run


class MetrikTest(unittest.TestCase):
    def test_f1_per_kelas_dan_macro(self):
        result = summarize(np.array([0, 0, 1, 2]), np.array([0, 1, 1, 2]))
        self.assertEqual(result["accuracy"], 0.75)
        self.assertAlmostEqual(result["f1"]["sangat_segar"], 2 / 3)
        self.assertAlmostEqual(result["macro_f1"], (2 / 3 + 2 / 3 + 1) / 3)
        self.assertEqual(result["confusion"][0], [1, 1, 0])

    def test_kelas_yang_tidak_ada_tidak_menurunkan_macro_f1(self):
        self.assertEqual(summarize(np.array([0, 0]), np.array([0, 0]))["macro_f1"], 1.0)

    def test_temperature_scaling_menurunkan_ece_model_terlalu_yakin(self):
        rng = np.random.default_rng(0)
        actual = rng.integers(0, 3, 600)
        guess = np.where(rng.random(600) < 0.6, actual, (actual + 1) % 3)
        logits = np.eye(3)[guess] * 12.0
        temperature = fit_temperature(logits, actual)
        self.assertGreater(temperature, 1.0)
        before = expected_calibration_error(softmax(logits), actual)
        after = expected_calibration_error(softmax(logits, temperature), actual)
        self.assertLess(after, before)

    def test_ambang_keyakinan(self):
        probabilities = np.array([[0.95, 0.03, 0.02]] * 5 + [[0.5, 0.3, 0.2]] * 5)
        actual = np.array([0] * 5 + [1] * 5)
        self.assertAlmostEqual(choose_threshold(probabilities, actual), 0.51)
        self.assertEqual(choose_threshold(probabilities, np.full(10, 2)), 0.7)


class DafifTest(unittest.TestCase):
    def test_ditolak_gagal_dan_ganda_dibuang(self):
        with tempfile.TemporaryDirectory() as folder:
            crops = Path(folder, "crops")
            crops.mkdir()
            for name in ("a.jpg", "b.jpg"):
                (crops / name).write_bytes(b"x")
            pd.DataFrame(
                {
                    "source_path": ["1", "2", "3", "4"], "file": ["a.jpg", "a.jpg", "b.jpg", "c.jpg"],
                    "sha256": ["a", "a", "b", "c"], "label": "segar", "eye_found": [True, True, True, False],
                }
            ).to_csv(Path(folder, "dafif_manifest.csv"), index=False)
            self.assertEqual(load_dafif(Path(folder))["file"].tolist(), ["a.jpg", "b.jpg"])
            self.assertEqual(load_dafif(Path(folder), {"b.jpg"})["file"].tolist(), ["a.jpg"])


class DataTest(unittest.TestCase):
    def test_bobot_kelas_berbanding_terbalik(self):
        weights = class_weights(np.array([0] * 6 + [1] * 3 + [2] * 3))
        self.assertLess(weights[0], weights[1])
        self.assertAlmostEqual(weights.mean(), 1.0)

    def test_kelas_kosong_ditolak(self):
        with self.assertRaises(ValueError):
            class_weights(np.array([0, 1]))

    def test_praproses_menghasilkan_ukuran_model(self):
        array = preprocess.to_array(Image.new("RGB", (300, 200), (128, 128, 128)))
        self.assertEqual(array.shape, (3, 224, 224))
        self.assertAlmostEqual(float(array[0, 0, 0]), (128 / 255 - 0.485) / 0.229, places=5)


class BaselineTest(unittest.TestCase):
    def test_mayoritas(self):
        self.assertEqual(majority(np.array([2, 2, 0]), 3).tolist(), [2, 2, 2])

    def test_klasifikasi_warna_membedakan_warna(self):
        images = [Image.new("RGB", (64, 64), c) for c in ((200, 20, 20), (20, 200, 20), (20, 20, 200))]
        x = np.stack([hsv_features(i) for i in images] * 4)
        y = np.array([0, 1, 2] * 4)
        model = HsvClassifier().fit(x, y, x, y, lambda a, b: float((a == b).mean()))
        self.assertEqual(model.predict(x[:3]).tolist(), [0, 1, 2])


class GabungRingkasanTest(unittest.TestCase):
    def _summary(self, seed, smoke=False):
        return {"smoke": smoke, "git_ref": "abc", "runs": [{"arch": "mobilenet_v2", "seed": seed}]}

    def test_run_paralel_digabung(self):
        runs = combine_summaries(
            [self._summary(43), self._summary(42)], {("mobilenet_v2", 42), ("mobilenet_v2", 43)}
        )
        self.assertEqual([r["seed"] for r in runs], [42, 43])
        self.assertEqual(runs[0]["git_ref"], "abc")

    def test_run_hilang_ganda_atau_uji_cepat_ditolak(self):
        for summaries in ([self._summary(42)], [self._summary(42)] * 2, [self._summary(43, smoke=True)]):
            with self.assertRaises(ValueError):
                combine_summaries(summaries, {("mobilenet_v2", 42), ("mobilenet_v2", 43)})


class PemilihanTest(unittest.TestCase):
    def _runs(self, mobile, efficient):
        return [
            {"arch": arch, "seed": seed, "best": {"validation_macro_f1": value}}
            for arch, values in (("mobilenet_v2", mobile), ("efficientnet_b0", efficient))
            for seed, value in enumerate(values)
        ]

    def test_rata_rata_tertinggi_menang(self):
        chosen = select_run(self._runs([0.70, 0.71], [0.80, 0.78]))
        self.assertEqual((chosen["arch"], chosen["seed"]), ("efficientnet_b0", 0))

    def test_selisih_kecil_memilih_yang_ringan(self):
        chosen = select_run(self._runs([0.800, 0.802], [0.803, 0.805]))
        self.assertEqual((chosen["arch"], chosen["seed"]), ("mobilenet_v2", 1))

    def test_harus_mengalahkan_semua_baseline(self):
        baselines = {"mayoritas": {"macro_f1": 0.2}, "hsv": {"macro_f1": 0.5}}
        self.assertTrue(passes({"macro_f1": 0.6}, baselines))
        self.assertFalse(passes({"macro_f1": 0.45}, baselines))


if __name__ == "__main__":
    unittest.main()
