import unittest

import pandas as pd

from ml.scripts.merge_dafif import merge_manifests
from ml.scripts.run_prepare_dafif import duplicate_section, review_section


def part(*paths):
    return pd.DataFrame({"source_path": list(paths)})


def photos():
    return pd.DataFrame(
        {
            "source_path": ["a", "b", "c"], "file": ["x.jpg", "x.jpg", "y.jpg"], "sha256": ["x", "x", "y"],
            "species": "tuna", "day": [1, 2, 2], "session": 1, "label": "segar", "eye_found": True,
        }
    )


class LaporanTest(unittest.TestCase):
    def test_foto_identik_dilaporkan(self):
        self.assertIn("**1** foto muncul lebih dari sekali", "\n".join(duplicate_section(photos())))

    def test_potongan_ditolak_tidak_dihitung_dipakai(self):
        rejected = pd.DataFrame({"file": ["y.jpg"], "source_path": ["c"], "reason": ["mulut ikan"]})
        text = "\n".join(review_section(photos(), rejected))
        self.assertIn("**1** ditolak", text)
        self.assertIn("**2** dipakai", text)


class GabungTest(unittest.TestCase):
    def test_bagian_digabung(self):
        self.assertEqual(len(merge_manifests([part("a", "c"), part("b")], 3)), 3)

    def test_foto_ganda_ditolak(self):
        with self.assertRaises(ValueError):
            merge_manifests([part("a"), part("a")], 2)

    def test_bagian_hilang_ditolak(self):
        with self.assertRaises(ValueError):
            merge_manifests([part("a")], 2)


if __name__ == "__main__":
    unittest.main()
