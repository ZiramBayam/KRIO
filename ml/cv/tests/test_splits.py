import unittest

import numpy as np
import pandas as pd

from ml.cv.splits import DAY_FOLDS, day_folds, group_folds, random_folds, species_and_day_folds


def frame():
    return pd.DataFrame([{"day": d, "species": s} for d in range(1, 12) for s in ("a", "b", "c")])


class LipatanTest(unittest.TestCase):
    def test_setiap_lipatan_hari_memuat_ketiga_kelas(self):
        label = lambda d: 0 if d <= 2 else 1 if d <= 4 else 2  # noqa: E731
        for held in DAY_FOLDS:
            self.assertEqual({label(d) for d in held}, {0, 1, 2})
        self.assertEqual(sorted(DAY_FOLDS[0] + DAY_FOLDS[1]), list(range(1, 12)))

    def test_hari_dan_spesies_yang_dinilai_tidak_dilatih(self):
        data = frame()
        for fit, score in species_and_day_folds(data):
            self.assertFalse(set(data.day.iloc[fit]) & set(data.day.iloc[score]))
            self.assertFalse(set(data.species.iloc[fit]) & set(data.species.iloc[score]))
        self.assertEqual(len(species_and_day_folds(data)), 6)

    def test_lipatan_lain_tidak_beririsan(self):
        data = frame()
        targets = np.arange(len(data)) % 3
        for folds in (day_folds(data), group_folds(data.species.to_numpy()), random_folds(targets)):
            for fit, score in folds:
                self.assertEqual(len(np.intersect1d(fit, score)), 0)
                self.assertGreater(len(score), 0)


if __name__ == "__main__":
    unittest.main()
