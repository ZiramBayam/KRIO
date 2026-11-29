import hashlib
import unittest
from unittest import mock

from PIL import Image, ImageDraw

from ml.cv.labels import c_split, d_label, dhash, near_duplicates, parse_c_path, parse_d_path
from ml.cv import sources
from ml.cv.sources import RemoteFile, folder_paths


class DatasetCTest(unittest.TestCase):
    def test_metadata_dari_path(self):
        row = parse_c_path("Chanos Chanos - Highly Fresh/IMG_20190930_070557.jpg")
        self.assertEqual(
            (row["species"], row["label"], row["period"], row["split"]),
            ("Chanos chanos", "sangat_segar", 1, "test"),
        )

    def test_spasi_ganda_pada_nama_folder(self):
        row = parse_c_path("Nibea Albiflora -  Highly Fresh/IMG_20191110_081522.jpg")
        self.assertEqual((row["species"], row["label"], row["split"]), ("Nibea albiflora", "sangat_segar", "train"))

    def test_split_menurut_periode_dan_spesies(self):
        self.assertEqual(c_split("Rastrelliger faughni", 2), "validation")
        self.assertEqual(c_split("Rastrelliger faughni", 3), "train")
        self.assertEqual(c_split("Johnius trachycephalus", 2), "train")
        self.assertEqual(c_split("Oreochromis niloticus", 1), "test")

    def test_tanggal_asing_ditolak(self):
        with self.assertRaises(ValueError):
            parse_c_path("Chanos Chanos - Fresh/IMG_20200101_000000.jpg")


class DatasetDTest(unittest.TestCase):
    def test_label_perkiraan_dari_hari(self):
        self.assertEqual(
            [d_label(day) for day in (1, 2, 3, 4, 5, 11)],
            ["sangat_segar"] * 2 + ["segar"] * 2 + ["tidak_segar"] * 2,
        )

    def test_metadata_dari_path(self):
        row = parse_d_path("Day 9/Session 1/Tuna/IMG.jpg")
        self.assertEqual((row["day"], row["session"], row["species"]), (9, 1, "tuna"))
        self.assertFalse(row["in_c_day_range"])
        self.assertEqual(row["split"], "external_test")


class UtilitasTest(unittest.TestCase):
    def test_gambar_sama_terdeteksi_dan_gambar_beda_tidak(self):
        left = Image.new("L", (64, 64), 0)
        ImageDraw.Draw(left).rectangle([0, 0, 20, 63], fill=255)
        right = Image.new("L", (64, 64), 0)
        ImageDraw.Draw(right).rectangle([40, 0, 63, 63], fill=255)
        hashes = [dhash(left), dhash(left.resize((48, 48))), dhash(right)]
        self.assertEqual(near_duplicates(hashes), [(0, 1)])

    def test_path_folder_bertingkat(self):
        folders = [{"id": "a", "name": "Day 1"}, {"id": "b", "name": "Tuna", "parent_id": "a"}]
        self.assertEqual(folder_paths(folders)["b"], "Day 1/Tuna")


class UnduhTest(unittest.TestCase):
    file = RemoteFile("a.jpg", "url", 3, hashlib.sha256(b"abc").hexdigest())

    def test_isi_rusak_diunduh_ulang(self):
        with mock.patch.object(sources, "fetch", side_effect=[b"ab", b"abc"]), mock.patch.object(sources.time, "sleep"):
            self.assertEqual(sources.download(self.file), b"abc")

    def test_selalu_rusak_ditolak(self):
        with mock.patch.object(sources, "fetch", return_value=b"x"), mock.patch.object(sources.time, "sleep"):
            with self.assertRaises(ValueError):
                sources.download(self.file)


if __name__ == "__main__":
    unittest.main()
