import unittest

import numpy as np
import pandas as pd

from ml.cv import study
from ml.cv.splits import block_folds


class StudiDuaKelasTest(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(0)
        self.y = np.tile([0, 1], 60)
        self.groups = np.repeat(np.arange(6), 20)
        self.good = np.column_stack([self.y * 4.0 + rng.normal(0, 0.1, 120), rng.normal(size=120)])
        self.folds = [(np.arange(80), np.arange(80, 120))]

    def test_fitur_baik_memberi_skor_penuh_dan_gabungan_ikut_dilaporkan(self):
        result = study.evaluate({"a": self.good, "b": self.good}, self.y, self.groups, self.folds)
        self.assertEqual(sorted(result), ["a", "b", "gabungan"])
        for entry in result.values():
            self.assertEqual(entry["scores"]["balanced_accuracy"], 1.0)
            self.assertEqual(entry["scores"]["balanced_accuracy_tuned"], 1.0)
            self.assertEqual(entry["scores"]["n"], 40)

    def test_ambang_dalam_tidak_memakai_data_nilai(self):
        held, values = study.inner_probabilities(self.good, self.y, np.arange(80), self.groups)
        self.assertEqual(sorted(held.tolist()), list(range(80)))
        self.assertEqual(len(values), 80)

    def test_oracle_memperbaiki_ambang_yang_bergeser(self):
        truth = np.array([0, 0, 1, 1])
        probability = np.array([0.6, 0.7, 0.8, 0.9])
        result = study.scores(truth, probability >= 0.5, probability)
        self.assertEqual(result["balanced_accuracy"], 0.5)
        self.assertEqual(result["balanced_accuracy_oracle"], 1.0)

    def test_rata_rata_beberapa_foto_mengurangi_derau(self):
        rng = np.random.default_rng(1)
        groups = np.repeat(np.arange(20), 30)
        truth = (groups % 2).astype(int)
        noisy = truth * 0.2 + 0.4 + rng.normal(0, 0.25, len(truth))
        one = study.bag_scores(truth, noisy, groups, 1)["balanced_accuracy"]
        many = study.bag_scores(truth, noisy, groups, 10)["balanced_accuracy"]
        self.assertGreater(many, one + 0.15)

    def test_acuan_diambil_dari_waktu_paling_awal(self):
        x = np.array([[1.0], [3.0], [10.0], [100.0], [104.0]])
        lot = np.array(["a", "a", "a", "b", "b"])
        order = np.array([1, 1, 2, 3, 5])
        delta, usable = study.reference_features(x, lot, order)
        self.assertEqual(delta[:, 0].tolist(), [-1.0, 1.0, 8.0, 0.0, 4.0])
        self.assertEqual(usable.tolist(), [False, False, True, False, True])


class BlokHariTest(unittest.TestCase):
    def test_setiap_hari_dinilai_sekali_tanpa_tetangga_dalam_blok(self):
        frame = pd.DataFrame({"day": list(range(1, 12))})
        folds = block_folds(frame)
        self.assertEqual(sorted(int(i) for _, score in folds for i in score), list(range(11)))
        for fit, score in folds:
            self.assertEqual(set(fit) & set(score), set())


if __name__ == "__main__":
    unittest.main()
