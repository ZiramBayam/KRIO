import hashlib
import json
import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from ml.cv import final_v4, gallery
from ml.cv.views import apply_view


class ModelFinalV4Test(unittest.TestCase):
    def test_masukan_dan_lingkaran_sama_dengan_saat_ciri_dipelajari(self):
        rng = np.random.default_rng(0)
        image = Image.fromarray(rng.integers(0, 255, (300, 260, 3), dtype=np.uint8))
        prepared = np.where(final_v4.eye_mask(), final_v4.to_input(image), final_v4.FILL)
        trained = np.asarray(apply_view(image, "mata"), dtype=np.float32).transpose(2, 0, 1) / 255
        self.assertEqual(prepared.shape, (3, 224, 224))
        self.assertTrue(np.allclose(prepared, trained, atol=1e-6))

    def test_kepala_dan_ambang_sama_dengan_model_sebelumnya(self):
        class Session:
            def get_inputs(self):
                return [type("I", (), {"name": "image"})()]

            def run(self, _, feed):
                assert feed["image"].shape == (1, 3, 224, 224)
                return [np.array([[0.9]], dtype=np.float32)]

        hasil = final_v4.FinalFreshnessModel("x", Session()).classify(Image.new("RGB", (50, 40)))
        self.assertEqual((hasil["freshness_class"], hasil["model_version"]), ("tidak_segar", "cv-eye-v4"))
        self.assertEqual((final_v4.THRESHOLD, final_v4.STRENGTH, final_v4.RADIUS), (0.5, 0.001, 0.42))

    def test_latih_kepala_menghasilkan_peluang_sama_dengan_scikit_learn(self):
        rng = np.random.default_rng(1)
        x = rng.normal(size=(120, 6))
        y = (x[:, 0] + rng.normal(0, 0.5, 120) > 0).astype(int)
        head, scaler, classifier = final_v4.train_head(x, y)
        self.assertTrue(np.allclose(final_v4.head_probability(x, head),
                                    classifier.predict_proba(scaler.transform(x))[:, 1]))


class BerkasModelV4Test(unittest.TestCase):
    def test_kepala_dan_hasil_tersimpan_cocok_dengan_kartu_model(self):
        folder = Path(__file__).resolve().parents[2] / "models" / "cv" / "final"
        raw = (folder / "cv-eye-v4-head.json").read_bytes()
        head = json.loads(raw)
        card = json.loads((folder / "cv-eye-v4.json").read_text(encoding="utf-8"))
        self.assertEqual(hashlib.sha256(raw).hexdigest(), card["head_sha256"])
        self.assertEqual({len(head[k]) for k in ("mean", "scale", "coefficient")}, {final_v4.FEATURES})
        self.assertEqual((card["model_version"], card["threshold"], card["logistic_c"], card["supersedes"]),
                         (final_v4.MODEL_VERSION, final_v4.THRESHOLD, final_v4.STRENGTH, "cv-eye-v3"))
        self.assertEqual(card["input"]["eye_radius"], final_v4.RADIUS)
        self.assertEqual(card["train_counts"]["C periode 2-3"], 3915)

    def test_prediksi_tersimpan_sama_dengan_ringkasan_di_kartu(self):
        import pandas as pd

        folder = Path(__file__).resolve().parents[2] / "models" / "cv" / "final"
        card = json.loads((folder / "cv-eye-v4.json").read_text(encoding="utf-8"))
        predictions = pd.read_csv(folder / "cv-eye-v4-predictions.csv")
        self.assertEqual(len(predictions), 7844)
        for name, result in card["results"].items():
            part = predictions[predictions["dataset"] == name]
            self.assertEqual(len(part), result["n"])
            self.assertAlmostEqual(float(part["correct"].mean()), result["accuracy"], places=3)
            predicted = (part["probability_not_fresh"] >= final_v4.THRESHOLD).to_numpy()
            self.assertEqual(bool(predicted.mean().round(3) == round(result["predicted_not_fresh_share"], 3)), True)


class EksporOnnxTest(unittest.TestCase):
    def test_onnx_sama_dengan_pytorch_pada_jaringan_kecil(self):
        try:
            import onnx  # noqa: F401
            import onnxruntime  # noqa: F401
            import timm  # noqa: F401
            import torch
        except ImportError:
            self.skipTest("butuh torch, timm, onnx, dan onnxruntime")
        rng = np.random.default_rng(2)
        with tempfile.TemporaryDirectory() as folder:
            paths = []
            for index in range(6):
                path = Path(folder, f"{index}.png")
                Image.fromarray(rng.integers(0, 255, (90, 70, 3), dtype=np.uint8)).save(path)
                paths.append(str(path))
            extractor = final_v4.build_extractor("vit_tiny_patch16_224", pretrained=False)
            features = final_v4.extract_features(extractor, paths)
            y = np.array([0, 1] * 3)
            head, _, _ = final_v4.train_head(features, y)
            model = final_v4.build_final(extractor, head)
            onnx_path = Path(folder, "model.onnx")
            final_v4.export_onnx(model, final_v4.load_batch(paths[:2]), onnx_path)
            exported = final_v4.onnx_probabilities(onnx_path, paths, batch=4)
            reference = final_v4.head_probability(features, head)
            self.assertLess(float(np.abs(exported - reference).max()), 5e-3)
            self.assertEqual(features.shape, (6, 192))


class GaleriTest(unittest.TestCase):
    def test_halaman_memuat_semua_foto_dan_keterangan(self):
        self.assertEqual(gallery.caption(1, 0.31), "Asli: tidak segar\nModel: segar (P=0,31)")
        with tempfile.TemporaryDirectory() as folder:
            items = []
            for index in range(7):
                path = Path(folder, f"{index}.png")
                Image.new("RGB", (50, 40), (index * 30, 20, 20)).save(path)
                items.append({"path": str(path), "y": index % 2, "probability": 0.2 + 0.1 * index})
            written = gallery.pages(items, Path(folder, "galeri"), "uji", per_page=6, columns=3, radius=0.42)
            self.assertEqual([p.name for p in written], ["uji_halaman_001.jpg", "uji_halaman_002.jpg"])
            self.assertTrue(all(p.stat().st_size > 1000 for p in written))


if __name__ == "__main__":
    unittest.main()
