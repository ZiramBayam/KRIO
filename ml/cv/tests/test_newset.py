import tempfile
import unittest
from pathlib import Path

from PIL import Image

from ml.cv.newset import load_new


class DatasetBaruTest(unittest.TestCase):
    def test_satu_salinan_per_gambar_asli_dan_label_dari_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            def save(split, label, name):
                path = Path(folder, split, label); path.mkdir(parents=True, exist_ok=True)
                Image.new("RGB", (8, 8)).save(path / name)
            for copy in "abc":
                save("train", "eye-fresh", f"mataSegar1_jpeg.rf.{copy}.jpg")
            save("train", "eye-non-fresh", "mataTidakSegar2.rf.x.jpg")
            save("valid", "eye-fresh", "IMG_7.jpg")
            save("valid", "gill-fresh", "gill.jpg")
            frame = load_new(Path(folder))
            self.assertEqual(sorted(zip(frame.group, frame.y)), [("train", 0), ("train", 1), ("valid", 0)])
            with self.assertRaises(FileNotFoundError):
                load_new(Path(folder, "kosong"))


if __name__ == "__main__":
    unittest.main()
