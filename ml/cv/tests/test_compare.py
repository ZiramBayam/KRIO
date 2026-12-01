import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from ml.cv import compare
from ml.scripts.compare_models import list_photos, parse_models


class PerbandinganTest(unittest.TestCase):
    def test_skor_model_sempurna_dan_terbalik(self):
        truth = np.array([0, 0, 1, 1])
        good = compare.scores(truth, np.array([0.1, 0.2, 0.8, 0.9]))
        self.assertEqual((good["accuracy"], good["macro_f1"], good["auc"]), (1.0, 1.0, 1.0))
        bad = compare.scores(truth, np.array([0.9, 0.8, 0.2, 0.1]))
        self.assertEqual((bad["accuracy"], bad["auc"], bad["recall_not_fresh"]), (0.0, 0.0, 0.0))
        self.assertEqual(good["confusion"], [[2, 0], [0, 2]])

    def test_tebak_mayoritas_dan_kesepakatan(self):
        base = compare.majority(np.array([0, 0, 0, 1]))
        self.assertEqual(base["accuracy"], 0.75)
        self.assertAlmostEqual(base["macro_f1"], 0.4286, places=3)
        self.assertEqual(compare.agreement(np.array([0.2, 0.8]), np.array([0.4, 0.3])), 0.5)

    def test_foto_dibaca_per_kelompok_dan_kelas(self):
        with tempfile.TemporaryDirectory() as folder:
            for group, label in (("test", "eye-fresh"), ("test", "eye-non-fresh"), ("valid", "eye-fresh"), ("test", "gill-fresh")):
                path = Path(folder, group, label); path.mkdir(parents=True, exist_ok=True)
                Image.new("RGB", (8, 8)).save(path / "a.jpg")
            frame = list_photos(Path(folder), "eye-fresh", "eye-non-fresh")
            self.assertEqual(sorted(zip(frame.group, frame.label)), [("test", 0), ("test", 1), ("valid", 0)])
            with self.assertRaises(SystemExit):
                list_photos(Path(folder), "tidak-ada", "juga-tidak")
            with self.assertRaises(SystemExit):
                parse_models(["v3=/tidak/ada.onnx"])


if __name__ == "__main__":
    unittest.main()
