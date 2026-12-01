import unittest

import numpy as np

from ml.cv import combine


class KombinasiTest(unittest.TestCase):
    def setUp(self):
        rng = np.random.default_rng(0)
        self.y = np.tile([0, 1], 90)
        self.groups = np.repeat(np.arange(6), 30)
        self.day = np.repeat(np.arange(1, 7), 30)
        self.good = np.column_stack([self.y * 4 + rng.normal(0, 0.3, 180), rng.normal(size=(180, 4))])
        self.noise = rng.normal(size=(180, 5))

    def test_semua_pengklasifikasi_mengenali_fitur_yang_memisahkan(self):
        for name in (*combine.CHEAP, "mlp"):
            p = combine.fit_predict(name, self.good[:120], self.y[:120], self.good[120:])
            self.assertGreater(((p >= 0.5) == self.y[120:]).mean(), 0.85, name)

    def test_regresi_hari_memetakan_hari_ke_label(self):
        rng = np.random.default_rng(2)
        day = rng.integers(1, 12, 400)
        y = (day > 4).astype(int)
        x = np.column_stack([day + rng.normal(0, 0.3, 400), rng.normal(size=(400, 3))])
        p = combine.fit_predict("regresi-hari", x[:300], y[:300], x[300:], day[:300])
        self.assertGreater(((p >= 0.5) == y[300:]).mean(), 0.85)

    def test_pemilihan_dari_data_latih_membuang_fitur_derau(self):
        result = combine.nested(
            {"baik": self.good, "derau": self.noise}, self.y, self.groups,
            [(np.arange(120), np.arange(120, 180))], ("logistik", "knn"))
        for name in ("terbaik tunggal", "pilih maju", "tumpuk (stacking)", "rata-rata semua"):
            self.assertIn(name, result)
        best = result["terbaik tunggal"]
        self.assertGreater((best["predicted"] == self.y[best["index"]]).mean(), 0.9)

    def test_penyamaan_kelompok_menghapus_geseran_sesi(self):
        group = np.repeat([0, 1], 50)
        x = np.random.default_rng(1).normal(size=(100, 3)) + group[:, None] * 10
        out = combine.standardize_by(x, group, np.ones(100, bool))
        self.assertTrue(np.allclose(out[group == 0].mean(0), out[group == 1].mean(0), atol=1e-6))
        source, target = combine.coral(x[:50], x[50:])
        self.assertTrue(np.allclose(source.mean(0), target.mean(0), atol=1e-6))

    def test_foto_kalibrasi_tidak_sehari_dengan_foto_uji(self):
        score = np.arange(180)
        y = (self.day > 3).astype(int)
        chosen, test = combine.calibration_split(score, y, self.day, 5)
        self.assertEqual(len(chosen), 10)
        self.assertFalse(set(self.day[chosen]) & set(self.day[test]))
        self.assertEqual(sorted(np.unique(y[test]).tolist()), [0, 1])


if __name__ == "__main__":
    unittest.main()
