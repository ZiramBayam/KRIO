import tempfile
import unittest
from pathlib import Path

import pandas as pd

from ml.eda.dataset_a import (
    PHASE_COLD_CHAIN,
    PHASE_PRECOOLING,
    build_dataset,
    excursion_segments,
    find_cold_chain_exit,
    label_phases,
    parse_sensor_name,
    read_sensor_file,
    resample_causal,
)


def _series(temps_c: list[float], step_min: int = 10) -> pd.DataFrame:
    times = pd.date_range("2019-07-09 08:00", periods=len(temps_c), freq=f"{step_min}min")
    return pd.DataFrame({"timestamp": times, "temp_c": temps_c})


def _write(path: Path, text: str, prefix: bytes = b"") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(prefix + text.encode("utf-8"))
    return path


class NamaSensorTest(unittest.TestCase):
    def test_posisi_dibaca_dari_nama_berkas(self):
        self.assertEqual(parse_sensor_name("S3_Rear_Top.csv"), (3, "rear", "top"))

    def test_nama_asing_ditolak(self):
        with self.assertRaises(ValueError):
            parse_sensor_name("catatan.csv")


class BacaBerkasTest(unittest.TestCase):
    def test_format_dua_header_dengan_akhiran_f(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(
                Path(td) / "a.csv",
                "Sensor,40007036.2-T1,,\n#,Time,T1,\n1,3/12/2019 12:28,32.0F,\n2,3/12/2019 12:33,41.0F,\n",
            )
            df = read_sensor_file(path)
            self.assertEqual([round(v, 3) for v in df["temp_c"]], [0.0, 5.0])

    def test_format_tanpa_nomor_baris(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(Path(td) / "a.csv", "Time,\n7/9/2019 8:57,50\n")
            df = read_sensor_file(path)
            self.assertAlmostEqual(df["temp_c"].iloc[0], 10.0)

    def test_baris_rusak_di_awal_diabaikan(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(
                Path(td) / "a.csv",
                ",,,\r\nSensor,x,,\r\n#,Time,T1,\r\n1,3/12/2019 12:26,32F,\r\n",
                prefix=b"\x95\xc8\xc0",
            )
            self.assertEqual(len(read_sensor_file(path)), 1)

    def test_nilai_kosong_dan_duplikat_dihitung(self):
        with tempfile.TemporaryDirectory() as td:
            path = _write(
                Path(td) / "a.csv",
                "Time,T1\n7/9/2019 8:57,50\n7/9/2019 8:57,50\n7/9/2019 9:07,\n",
            )
            df = read_sensor_file(path)
            self.assertEqual(df.attrs["n_duplicate_timestamps"], 1)
            self.assertEqual(df.attrs["n_unparsed"], 1)


class KeluarRantaiDinginTest(unittest.TestCase):
    def test_hangat_berkepanjangan_setelah_dingin_dipotong(self):
        df = _series([25.0, 2.0, 2.0] + [20.0] * 15)
        self.assertEqual(find_cold_chain_exit(df), 3)

    def test_lonjakan_singkat_dipertahankan(self):
        df = _series([25.0, 2.0, 20.0, 20.0, 2.0, 2.0])
        self.assertIsNone(find_cold_chain_exit(df))

    def test_prapendinginan_hangat_tidak_dianggap_keluar(self):
        df = _series([25.0] * 30 + [2.0, 2.0])
        self.assertIsNone(find_cold_chain_exit(df))


class ResampleTest(unittest.TestCase):
    def test_tidak_memakai_nilai_masa_depan(self):
        out = resample_causal(_series([1.0, 3.0], step_min=10))
        self.assertEqual(out["temp_c"].tolist(), [1.0, 1.0, 3.0])
        self.assertEqual(out["age_min"].tolist(), [0.0, 5.0, 0.0])

    def test_celah_panjang_menjadi_kosong(self):
        df = pd.DataFrame(
            {
                "timestamp": pd.to_datetime(["2019-07-09 08:00", "2019-07-09 09:00"]),
                "temp_c": [1.0, 2.0],
            }
        )
        out = resample_causal(df)
        self.assertTrue(pd.isna(out.loc[out["timestamp"] == "2019-07-09 08:30", "temp_c"]).all())


class FaseTest(unittest.TestCase):
    def test_excursion_hanya_setelah_dingin(self):
        out = label_phases(_series([20.0, 3.0, 6.0, 3.0]))
        self.assertEqual(
            out["phase"].tolist(),
            [PHASE_PRECOOLING] + [PHASE_COLD_CHAIN] * 3,
        )
        self.assertEqual(out["excursion"].tolist(), [False, False, True, False])


class DatasetTest(unittest.TestCase):
    def test_gabungan_dan_segmen_excursion(self):
        with tempfile.TemporaryDirectory() as td:
            _write(
                Path(td) / "Shipment 1 - Raw" / "S1_Front_Top.csv",
                "Time,T1\n7/9/2019 8:00,36\n7/9/2019 8:05,45\n7/9/2019 8:10,45\n7/9/2019 8:15,36\n",
            )
            df, summaries = build_dataset(td)
            self.assertEqual(len(df), 4)
            self.assertTrue(summaries[0].short_coverage)
            segments = excursion_segments(df)
            self.assertEqual(len(segments), 1)
            self.assertEqual(segments["duration_min"].iloc[0], 10.0)


if __name__ == "__main__":
    unittest.main()
