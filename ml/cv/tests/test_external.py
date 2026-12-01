import unittest

import numpy as np

from ml.cv.external import binary_report


class ModelLuarTest(unittest.TestCase):
    def test_model_sempurna_dan_model_terbalik(self):
        targets = np.array([0, 0, 1, 1, 2, 2])
        good = binary_report(np.array([0.1, 0.2, 0.3, 0.4, 0.8, 0.9]), targets, (0.5,))
        self.assertEqual(good["ekstrem"]["auc"], 1.0)
        self.assertEqual(good["segar dihitung segar"]["akurasi_seimbang@0.5"], 1.0)
        self.assertEqual(good["n"], 6)
        bad = binary_report(np.array([0.9, 0.8, 0.5, 0.5, 0.2, 0.1]), targets, (0.5,))
        self.assertEqual(bad["ekstrem"]["auc"], 0.0)


if __name__ == "__main__":
    unittest.main()
