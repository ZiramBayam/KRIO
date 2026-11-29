import json
import tempfile
import unittest
from pathlib import Path

import pandas as pd

from ml.cv.analysis import explanation, session_table
from ml.cv.predict import FreshnessModel, ModelNotAccepted

MANIFEST = pd.DataFrame(
    {"period": [1, 1], "label": ["sangat_segar", "segar"], "taken_on": ["2019-09-30", "2019-10-02"]}
)


class AnalisisTest(unittest.TestCase):
    def test_tanggal_per_kelas(self):
        self.assertIn("| 1 | 09-30 | 10-02 | - |", session_table(MANIFEST))

    def test_tanpa_berkas_diagnosis_tidak_ada_penjelasan(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(explanation(MANIFEST, Path(folder)), [])

    def test_penjelasan_memakai_angka_diagnosis(self):
        score = {"macro_f1": 0.71, "accuracy": 0.72}
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "cv_diagnosis.json").write_text(json.dumps({
                "random_split_control": {"held_out_same_sessions": score, "validation_other_session": score},
                "trained_runs": {"a": {"train": score}},
            }))
            Path(folder, "cv_variants.json").write_text(json.dumps(
                {"acuan": {"macro_f1_at_best_loss": 0.2, "highest_macro_f1": 0.3}}
            ))
            text = "\n".join(explanation(MANIFEST, Path(folder)))
        self.assertIn("tidak layak dipakai", text)
        self.assertIn("0.710", text)


class ModelDitolakTest(unittest.TestCase):
    def test_model_gagal_evaluasi_tidak_dapat_dimuat(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "metadata.json").write_text(
                json.dumps({"model_version": "cv-eye-v1", "status": "tidak dipakai: kalah dari baseline"})
            )
            with self.assertRaises(ModelNotAccepted):
                FreshnessModel(folder)


if __name__ == "__main__":
    unittest.main()
