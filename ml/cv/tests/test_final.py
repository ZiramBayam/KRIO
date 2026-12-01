import hashlib
import json
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

from ml.cv import final
from ml.cv.views import eye_view


class ModelFinalTest(unittest.TestCase):
    def test_masukan_dan_lingkaran_sama_dengan_saat_ciri_dipelajari(self):
        rng = np.random.default_rng(0)
        image = Image.fromarray(rng.integers(0, 255, (300, 260, 3), dtype=np.uint8))
        prepared = np.where(final.eye_mask(), final.to_input(image), final.FILL)
        trained = np.asarray(eye_view(image, final.RADIUS), dtype=np.float32).transpose(2, 0, 1) / 255
        self.assertEqual(prepared.shape, (3, 224, 224))
        self.assertTrue(np.allclose(prepared, trained, atol=1e-6))

    def test_kepala_tersimpan_sama_dengan_scikit_learn(self):
        from sklearn.linear_model import LogisticRegression
        from sklearn.preprocessing import StandardScaler

        rng = np.random.default_rng(1)
        x = rng.normal(size=(80, 5))
        y = (x[:, 0] + rng.normal(0, 0.5, 80) > 0).astype(int)
        scaler = StandardScaler().fit(x)
        model = LogisticRegression(C=final.STRENGTH).fit(scaler.transform(x), y)
        head = {"mean": scaler.mean_.tolist(), "scale": scaler.scale_.tolist(),
                "coefficient": model.coef_[0].tolist(), "intercept": float(model.intercept_[0])}
        self.assertTrue(np.allclose(final.head_probability(x, head),
                                    model.predict_proba(scaler.transform(x))[:, 1]))

    def test_keluaran_dan_ambang(self):
        class Session:
            def __init__(self, value):
                self.value = value

            def get_inputs(self):
                return [type("I", (), {"name": "image"})()]

            def run(self, _, feed):
                assert feed["image"].shape == (1, 3, 224, 224)
                return [np.array([[self.value]], dtype=np.float32)]

        photo = Image.new("RGB", (50, 40))
        spoiled = final.FinalFreshnessModel("x", Session(0.9)).classify(photo)
        self.assertEqual((spoiled["freshness_class"], spoiled["low_confidence"]), ("tidak_segar", False))
        self.assertEqual(spoiled["model_version"], "cv-eye-v3")
        older = final.FinalFreshnessModel("x", Session(0.9), version="cv-eye-v2").classify(photo)
        self.assertEqual(older["model_version"], "cv-eye-v2")
        unsure = final.FinalFreshnessModel("x", Session(0.4)).classify(photo)
        self.assertEqual((unsure["freshness_class"], unsure["confidence"], unsure["low_confidence"]),
                         ("segar", 0.6, True))


class BerkasModelTest(unittest.TestCase):
    def test_kepala_yang_disimpan_cocok_dengan_kartu_model(self):
        folder = Path(__file__).resolve().parents[2] / "models" / "cv" / "final"
        for version in ("cv-eye-v2", "cv-eye-v3"):
            raw = (folder / f"{version}-head.json").read_bytes()
            head, card = json.loads(raw), json.loads((folder / f"{version}.json").read_text(encoding="utf-8"))
            self.assertEqual(hashlib.sha256(raw).hexdigest(), card["head_sha256"])
            self.assertEqual({len(head[k]) for k in ("mean", "scale", "coefficient")}, {1024})
            self.assertEqual((card["model_version"], card["threshold"]), (version, final.THRESHOLD))
        self.assertEqual(final.MODEL_VERSION, "cv-eye-v3")


if __name__ == "__main__":
    unittest.main()
