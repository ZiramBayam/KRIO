import unittest

import numpy as np
import pandas as pd
from PIL import Image

from ml.cv.protocols import CROSS_SESSION, RANDOM_REFERENCE, cross_session_mean, protocols
from ml.cv.labels import binary_targets
from ml.cv.protocols import binary_folds
from ml.cv.views import apply_view, eye_view, whole_view


def manifest():
    rows = []
    for period in (1, 2, 3):
        for species in ("Rastrelliger faughni", "Johnius trachycephalus", "Nibea albiflora"):
            for label in ("sangat_segar", "segar"):
                split = "test" if period == 1 else "validation" if period == 2 and species[0] == "R" else "train"
                rows += [{"period": period, "species": species, "label": label, "split": split}] * 5
    return pd.DataFrame(rows)


class SkenarioTest(unittest.TestCase):
    def setUp(self):
        self.frame = manifest()
        self.folds = protocols(self.frame)

    def test_periode_uji_tidak_pernah_dipakai(self):
        for fit, score in self.folds.values():
            used = np.concatenate([fit, score])
            self.assertNotIn(1, set(self.frame["period"].to_numpy()[used]))

    def test_latih_dan_nilai_tidak_beririsan(self):
        for fit, score in self.folds.values():
            self.assertEqual(len(np.intersect1d(fit, score)), 0)
            self.assertGreater(len(score), 0)

    def test_lintas_sesi_hanya_spesies_bersama_pada_periode_3(self):
        _, score = self.folds["periode 2 ke 3"]
        self.assertEqual(set(self.frame["species"].to_numpy()[score]), {"Rastrelliger faughni"})

    def test_rata_rata_pemilihan_tanpa_skenario_acak(self):
        scores = dict.fromkeys(CROSS_SESSION, 0.5) | {RANDOM_REFERENCE: 1.0}
        self.assertEqual(cross_session_mean(scores), 0.5)


class TampilanTest(unittest.TestCase):
    image = Image.new("RGB", (100, 100), (200, 10, 10))

    def test_mata_menghapus_tepi_dan_latar_menghapus_tengah(self):
        eye, back = apply_view(self.image, "mata"), apply_view(self.image, "latar")
        self.assertEqual(eye.getpixel((0, 0)), (127, 127, 127))
        self.assertEqual(eye.getpixel((112, 112)), (200, 10, 10))
        self.assertEqual(back.getpixel((0, 0)), (200, 10, 10))
        self.assertEqual(back.getpixel((112, 112)), (127, 127, 127))

    def test_foto_utuh_memisahkan_ikan_dan_latar(self):
        box = (0.25, 0.4, 0.75, 0.6)
        fish, back = whole_view(self.image, box, "ikan"), whole_view(self.image, box, "latar")
        self.assertEqual(fish.size, (50, 50))
        self.assertEqual(fish.getpixel((25, 2)), (127, 127, 127))
        self.assertEqual(back.getpixel((50, 50)), (127, 127, 127))
        self.assertEqual(back.getpixel((22, 50)), (127, 127, 127))
        self.assertEqual(back.getpixel((5, 5)), (200, 10, 10))

    def test_radius_dan_normalisasi_warna(self):
        full = eye_view(self.image, None)
        small = eye_view(self.image, 0.2)
        self.assertEqual(full.getpixel((0, 0)), (200, 10, 10))
        self.assertEqual(small.getpixel((40, 40)), (127, 127, 127))
        r, g, b = eye_view(self.image, None, "gray-world").getpixel((5, 5))
        self.assertTrue(abs(r - g) <= 1 and abs(g - b) <= 1)
        with self.assertRaises(ValueError):
            eye_view(self.image, None, "sepia")

    def test_tampilan_asing_ditolak(self):
        with self.assertRaises(ValueError):
            apply_view(self.image, "insang")


class DuaKelasTest(unittest.TestCase):
    def test_hanya_tidak_segar_menjadi_satu(self):
        self.assertEqual(binary_targets(np.array([0, 1, 2, 1])).tolist(), [0, 0, 1, 0])

    def test_fitur_yang_memisahkan_memberi_skor_penuh(self):
        y = np.array([0, 1] * 20)
        x = np.column_stack([y * 10.0, np.ones(40)])
        result = binary_folds(x, y, [(np.arange(20), np.arange(20, 40))])
        self.assertEqual(result, {"balanced_accuracy": 1.0, "auc": 1.0})


if __name__ == "__main__":
    unittest.main()
