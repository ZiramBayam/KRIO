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


class MetadataTest(unittest.TestCase):
    def test_kernel_selalu_privat(self):
        for name, job in JOBS.items():
            metadata = kernel_metadata("pengguna", name, job)
            self.assertEqual(metadata["is_private"], "true")
            self.assertEqual(metadata["id"], f"pengguna/krio-{name}")


if __name__ == "__main__":
    unittest.main()
