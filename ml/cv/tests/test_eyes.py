import unittest

from ml.cv.eyes import Detection, crop_box, select_eye, select_fish


def det(score, left, top, side, height=None):
    return Detection(score, (left, top, left + side, top + (height or side)))


class PilihMataTest(unittest.TestCase):
    def test_kotak_terlalu_besar_atau_gepeng_diabaikan(self):
        eye = det(0.2, 100, 100, 150)
        found = select_eye([det(0.9, 0, 0, 2000), det(0.8, 5, 5, 300, 60), eye], 3000, 3000)
        self.assertEqual(found, eye)

    def test_skor_rendah_tidak_dipakai(self):
        self.assertIsNone(select_eye([det(0.01, 10, 10, 150)], 3000, 3000))


class PilihIkanTest(unittest.TestCase):
    def test_kotak_kecil_dan_seluruh_gambar_diabaikan(self):
        fish = det(0.3, 100, 1000, 2000, 700)
        found = select_fish([det(0.9, 0, 0, 150), det(0.8, 0, 0, 3000), fish], 3000, 3000)
        self.assertEqual(found, fish)


class PotongTest(unittest.TestCase):
    def test_persegi_berpusat_di_mata(self):
        self.assertEqual(crop_box((100, 100, 200, 180), 1000, 1000, factor=1.6), (70, 60, 230, 220))

    def test_digeser_agar_tetap_di_dalam_gambar(self):
        self.assertEqual(crop_box((0, 0, 100, 100), 1000, 1000, factor=1.6), (0, 0, 160, 160))
        self.assertEqual(crop_box((950, 950, 1000, 1000), 1000, 1000, factor=2.0), (900, 900, 1000, 1000))


if __name__ == "__main__":
    unittest.main()
