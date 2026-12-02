import unittest

import numpy as np
import pandas as pd

from ml.cv import crossset


def rows(model, latih, values, rate=0.5):
    return [{"model": model, "family": "f", "data_latih": latih, "uji": t, "macro_f1": v, "pos_rate": rate}
            for t, v in values.items()]


class UjiLintasDatasetTest(unittest.TestCase):
    def test_ujian_yang_boleh_diisi_tanpa_dataset_latih(self):
        self.assertEqual(crossset.held_out("D"), ["C periode 1", "C periode 2-3", "MFED", "Baru"])
        self.assertEqual(crossset.held_out("C+MFED+D"), ["C periode 1", "Baru"])
        self.assertEqual(crossset.held_out("luar"), list(crossset.TESTS))

    def test_tabel_lebar_memberi_kosong_pada_data_latih_dan_menghitung_dari_sel_terisi(self):
        long = pd.DataFrame(
            rows("A", "D", {"C periode 1": 0.5, "C periode 2-3": 0.4, "MFED": 0.6, "Baru": 0.3})
            + rows("B", "C+MFED+D", {"C periode 1": 0.7, "Baru": 0.5}))
        table = crossset.wide(long).set_index("model")
        self.assertTrue(np.isnan(table.loc["A", "D"]))
        self.assertEqual(table.loc["A", "jumlah_ujian"], 4)
        self.assertAlmostEqual(table.loc["A", "rata_rata"], 0.45)
        self.assertEqual(table.loc["A", "terendah"], 0.3)
        self.assertEqual(table.loc["B", "jumlah_ujian"], 2)
        shown = crossset.render(crossset.wide(long)).set_index("model")
        self.assertEqual(shown.loc["A", "D"], "-")
        self.assertEqual(shown.loc["B", "MFED"], "-")

    def test_menebak_satu_kelas_atau_satu_ujian_tidak_diurutkan(self):
        long = pd.DataFrame(
            rows("baik", "D", {"C periode 1": 0.5, "MFED": 0.6})
            + rows("satukelas", "D", {"C periode 1": 0.9, "MFED": 0.9}, rate=0.02)
            + rows("sedikit", "C+MFED+D", {"Baru": 0.9}))
        table = crossset.wide(long)
        self.assertEqual(crossset.ranking(table)["model"].tolist(), ["baik"])

    def test_urutan_memakai_terendah_lalu_rata_rata(self):
        long = pd.DataFrame(
            rows("stabil", "D", {"C periode 1": 0.5, "MFED": 0.5})
            + rows("timpang", "D", {"C periode 1": 0.9, "MFED": 0.3}))
        self.assertEqual(crossset.ranking(crossset.wide(long))["model"].tolist(), ["stabil", "timpang"])

    def test_sel_yang_seharusnya_ada_tapi_kosong_dilaporkan(self):
        long = pd.DataFrame(rows("A", "D", {"C periode 1": 0.5, "C periode 2-3": 0.4, "MFED": 0.6}))
        self.assertEqual(crossset.gaps(long), [("A", "D", "Baru")])


if __name__ == "__main__":
    unittest.main()
