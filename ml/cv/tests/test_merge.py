import unittest

import pandas as pd

from ml.scripts.merge_dafif import merge_manifests


def part(*paths):
    return pd.DataFrame({"source_path": list(paths)})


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
