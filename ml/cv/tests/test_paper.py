import unittest

import numpy as np
import pandas as pd

from ml.cv.paper import random_split, species_classes


def manifest():
    return pd.DataFrame(
        [{"species": s, "label": l} for s in ("B", "A") for l in ("sangat_segar", "segar", "tidak_segar")] * 10
    )


class ReplikasiTest(unittest.TestCase):
    def test_kelas_gabungan_spesies_dan_kesegaran(self):
        targets, names = species_classes(manifest())
        self.assertEqual(len(names), 6)
        self.assertEqual(names[0], "A | sangat_segar")
        self.assertEqual(targets[0], 3)
        self.assertEqual(targets[0] % 3, 0)

    def test_split_60_20_20_tanpa_irisan(self):
        parts = random_split(manifest())
        self.assertEqual([len(parts[n]) for n in ("train", "validation", "test")], [36, 12, 12])
        together = np.concatenate(list(parts.values()))
        self.assertEqual(len(np.unique(together)), 60)


if __name__ == "__main__":
    unittest.main()
