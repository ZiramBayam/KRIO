import tempfile
import unittest
from pathlib import Path

import numpy as np
import pandas as pd

from ml.cv import replication as r
from ml.cv.dataset import load_silver_barb


class ReplikasiTest(unittest.TestCase):
    def test_pembagian_tidak_tumpang_tindih_dan_berstrata(self):
        y = np.repeat([0, 1, 2], [200, 100, 100])
        train, validation, test = r.split_70_15_15(y)
        self.assertEqual(sorted(np.concatenate([train, validation, test]).tolist()), list(range(400)))
        self.assertEqual(np.bincount(y[test]).tolist(), [30, 15, 15])
        self.assertEqual(np.bincount(y[r.undersample(train, y)]).tolist(), [70, 70, 70])

    def test_strata_spesies_dan_kelas_terjaga(self):
        strata = np.array([f"{s}|{c}" for s in ("a", "b") for c in (0, 1) for _ in range(40)])
        _, validation, test = r.split_70_15_15(strata)
        for part in (validation, test):
            self.assertEqual(sorted(np.unique(strata[part], return_counts=True)[1].tolist()), [6, 6, 6, 6])

    def test_pasangan_dua_sudut_dan_slot(self):
        frame = pd.DataFrame(
            {"day": 1, "session": 2, "species": "tuna", "source_path": [f"{i:03d}" for i in range(41)],
             "path": [f"p{i:03d}" for i in range(41)]}
        )
        pairs = r.pair_views(frame)
        self.assertEqual(len(pairs), 20)
        self.assertEqual((pairs["first"].iloc[0], pairs["second"].iloc[0]), ("p000", "p001"))
        self.assertEqual(sorted(pairs["slot"].unique()), list(range(10)))
        train, validation, test = r.known_stage_split(pairs)
        self.assertEqual((len(train), len(validation), len(test)), (16, 2, 2))
        slots = pairs["slot"].to_numpy()
        self.assertFalse(set(slots[train]) & set(slots[test]))

    def test_tiga_tingkat(self):
        self.assertEqual(r.three_grades(np.array([9.0, 7.0, 6.9, 5.0, 4.9])).tolist(), [0, 0, 1, 1, 2])

    def test_label_dataset_ketiga_dari_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("C1", "C3"):
                target = Path(folder, "freshness-fish-dataset", "Freshness Fish Dataset", name)
                target.mkdir(parents=True)
                (target / "a.jpg").write_bytes(b"x")
            frame = load_silver_barb(Path(folder))
            self.assertEqual(frame["label"].tolist(), ["sangat_segar", "tidak_segar"])


if __name__ == "__main__":
    unittest.main()
