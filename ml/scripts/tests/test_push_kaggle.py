import json
import unittest

from ml.scripts.push_kaggle import JOBS, NOTEBOOK_DIR, kernel_metadata, render_notebook


class RenderNotebookTest(unittest.TestCase):
    def test_semua_notebook_menerima_commit(self):
        for job in JOBS.values():
            source = (NOTEBOOK_DIR / job.notebook).read_text(encoding="utf-8")
            rendered = json.loads(render_notebook(source, "abc123"))
            code = "".join("".join(cell["source"]) for cell in rendered["cells"])
            self.assertIn('REF = "abc123"', code)

    def test_notebook_tanpa_baris_ref_ditolak(self):
        with self.assertRaises(ValueError):
            render_notebook(json.dumps({"cells": []}), "abc123")


class ArgumenTest(unittest.TestCase):
    def test_argumen_disisipkan(self):
        source = (NOTEBOOK_DIR / "05_prepare_dafif.ipynb").read_text(encoding="utf-8")
        rendered = json.loads(render_notebook(source, "abc123", ["--limit", "12"]))
        code = "".join("".join(cell["source"]) for cell in rendered["cells"])
        self.assertIn('ARGS = ["--limit", "12"]', code)

    def test_notebook_tanpa_baris_argumen_ditolak(self):
        source = (NOTEBOOK_DIR / "01_eda_dataset_a.ipynb").read_text(encoding="utf-8")
        with self.assertRaises(ValueError):
            render_notebook(source, "abc123", ["--limit", "12"])


class MetadataTest(unittest.TestCase):
    def test_checkpoint_dataset_dilampirkan(self):
        metadata = kernel_metadata(
            "u", "prepare-dafif", JOBS["prepare-dafif"], datasets=("u/krio-ckpt-prepare-dafif",)
        )
        self.assertEqual(metadata["dataset_sources"], ["u/krio-ckpt-prepare-dafif"])

    def test_lanjutan_melampirkan_keluaran_dan_cpu_bisa_dipaksa(self):
        metadata = kernel_metadata("u", "prepare-dafif", JOBS["prepare-dafif"], gpu=False, resume="prepare-dafif")
        self.assertEqual(metadata["enable_gpu"], "false")
        self.assertEqual(metadata["kernel_sources"], ["u/krio-prepare-dafif"])

    def test_kernel_selalu_privat(self):
        for name, job in JOBS.items():
            metadata = kernel_metadata("pengguna", name, job)
            self.assertEqual(metadata["is_private"], "true")
            self.assertEqual(metadata["id"], f"pengguna/krio-{name}")


if __name__ == "__main__":
    unittest.main()
