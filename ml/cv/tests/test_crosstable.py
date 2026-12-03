import unittest

import numpy as np
import pandas as pd

from ml.cv import crosstable, crossset


class TabelLintasTest(unittest.TestCase):
    def test_data_latih_swin_menurut_nama_run(self):
        self.assertEqual(crosstable.swin_training("rusan_5_lipatan_0_mlp"), "C+C1+D+K")
        self.assertEqual(crosstable.swin_training("jujur_D_hari_baru_1_mlp"), "C+D+K")
        self.assertEqual(crosstable.swin_training("jujur_sumber_baru_0_mlp"), "D+K")
        self.assertEqual(crosstable.swin_training("jujur_sumber_baru_1_mlp"), "C+K")
        self.assertEqual(crosstable.swin_training("jujur_sumber_baru_2_mlp"), "C+D")

    def test_mbbe_tidak_diuji_pada_semua_c_dan_prd_tetap_diuji_pada_periode_1(self):
        y = np.array([0, 1] * 10)
        sets = pd.DataFrame([{"model": m, "family": f, "set": t, "y": v, "probability": 0.3 + 0.4 * v}
                             for m, f in (("p", crosstable.PRD), ("m", crosstable.MBBE))
                             for t in ("C periode 1", "D", "MFED") for v in y])
        new = pd.DataFrame({"path": [str(i) for i in range(20)], "y": y})
        deep = pd.DataFrame([{"model": m, "family": f, "path": str(i), "probability": 0.3 + 0.4 * y[i]}
                             for m, f in (("p", crosstable.PRD), ("m", crosstable.MBBE)) for i in range(20)])
        long = pd.DataFrame(crosstable.stored_rows(sets, deep, new))
        shown = {(m, t) for m, t in zip(long["model"], long["uji"])}
        self.assertIn(("p", "C periode 1"), shown)
        self.assertNotIn(("m", "C periode 1"), shown)
        self.assertIn(("m", "Baru"), shown)
        self.assertEqual(crossset.gaps(long), [])

    def test_pihak_lain_diuji_pada_semua_ujian(self):
        y = np.array([0, 1] * 10)
        sets = pd.DataFrame([{"set": t, "y": v, "peluang_potongan_1.0": 0.3 + 0.4 * v}
                             for t in ("C periode 1", "C periode 2-3", "D", "MFED") for v in y])
        new = pd.DataFrame({"y": y, "peluang_potongan_1.0": 0.3 + 0.4 * y})
        long = pd.DataFrame(crosstable.external_rows(sets, new))
        self.assertEqual(set(long["uji"]), set(crossset.TESTS))
        self.assertEqual(crossset.gaps(long), [])

    def test_convnext_hanya_dua_ujian(self):
        y = np.array([0, 1] * 10)
        logits = np.stack([-(y - 0.5), (y - 0.5)], 1) * 2.0
        long = pd.DataFrame(crosstable.finetune_rows("x", logits, y, logits, y))
        self.assertEqual(set(long["uji"]), {"Baru", "C periode 1"})


if __name__ == "__main__":
    unittest.main()
