import unittest

import numpy as np
import pandas as pd

from ml.cv import crossset
from ml.scripts.run_evaluate_all_sets import build_tests, evaluate_combo


def fake(rng, n, keys):
    y = (np.arange(n) % 2).astype(int)
    return y, {k: rng.normal(size=(n, 12)) + y[:, None] * 0.5 for k in keys}


class UjiSemuaDatasetTest(unittest.TestCase):
    def test_kombinasi_hanya_diuji_pada_dataset_yang_bukan_data_latih(self):
        rng = np.random.default_rng(0)
        keys = ["a", "b"]
        y_c, f_c = fake(rng, 60, keys)
        y_d, f_d = fake(rng, 50, keys)
        y_m, f_m = fake(rng, 70, keys)
        y_1, f_1 = fake(rng, 30, keys)
        y_n, f_n = fake(rng, 40, keys)
        new = pd.DataFrame({"y": y_n, "group": ["test"] * 20 + ["train"] * 20})
        features, labels = {"C": f_c, "D": f_d, "MFED": f_m}, {"C": y_c, "D": y_d, "MFED": y_m}
        names = ("D",)
        tests = build_tests(names, features, labels, new, f_n, f_1, y_1)
        rows = evaluate_combo(names, y_d, np.array(["D"] * len(y_d)), {k: f_d[k] for k in keys}, tests, keys,
                              classifiers=("logistik", "knn"))
        long = pd.DataFrame(rows)
        self.assertNotIn("D", set(long["uji"]))
        self.assertEqual(set(long["uji"]), {"C periode 1", "C periode 2-3", "MFED", "Baru", "Baru (valid+test)",
                                            "Baru (train satu salinan)"})
        self.assertEqual(crossset.gaps(long), [])
        self.assertEqual(long["model"].nunique(), 2 * 2 + 4)
        self.assertTrue(long["pos_rate"].between(0, 1).all())
        baru = long[(long["uji"] == "Baru") & (long["model"] == "a + logistik")].iloc[0]
        self.assertEqual(baru["n"], 40)

    def test_kombinasi_penuh_hanya_punya_dua_ujian(self):
        rng = np.random.default_rng(1)
        keys = ["a"]
        y_1, f_1 = fake(rng, 20, keys)
        y_n, f_n = fake(rng, 20, keys)
        new = pd.DataFrame({"y": y_n, "group": ["test"] * 10 + ["train"] * 10})
        tests = build_tests(("C", "MFED", "D"), {}, {}, new, f_n, f_1, y_1)
        self.assertEqual(list(tests), ["C periode 1", "Baru"])


if __name__ == "__main__":
    unittest.main()
