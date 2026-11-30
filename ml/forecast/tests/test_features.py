import unittest

import numpy as np
import pandas as pd

from ml.forecast.features import FEATURES, build_features, sensor_features
from ml.forecast.split import SPLIT, split_by_shipment


def _sensor(temps, shipment=1, name="S1_Front_Top", start="2019-07-09 06:00"):
    n = len(temps)
    return pd.DataFrame(
        {
            "shipment": shipment,
            "sensor": name,
            "position_longitudinal": "front",
            "position_vertical": "top",
            "timestamp": pd.date_range(start, periods=n, freq="5min"),
            "temp_c": np.asarray(temps, dtype=float),
            "excursion": np.asarray(temps, dtype=float) > 4,
        }
    )


class FiturTest(unittest.TestCase):
    def test_lag_rata_rata_dan_laju(self):
        out = build_features(_sensor(range(30)))
        row = out.iloc[20]
        self.assertEqual(row["lag_5m"], 19)
        self.assertEqual(row["lag_60m"], 8)
        self.assertAlmostEqual(row["mean_15m"], np.mean([17, 18, 19, 20]))
        self.assertAlmostEqual(row["rate_short"], 3 / 15)
        self.assertEqual(row["minutes_since_start"], 100)
        self.assertEqual(row["position_vertical_code"], 0)
        self.assertTrue(set(FEATURES) <= set(out.columns))

    def test_jam_disandikan_siklik(self):
        out = build_features(_sensor([1.0, 1.0]))
        self.assertAlmostEqual(out["hour_sin"].iloc[0], 1.0)
        self.assertAlmostEqual(out["hour_cos"].iloc[0], 0.0, places=9)

    def test_fitur_tidak_berubah_bila_masa_depan_diubah(self):
        temps = np.linspace(0, 5, 60)
        changed = temps.copy()
        changed[31:] = 99.0
        before = build_features(_sensor(temps))[FEATURES].iloc[:31]
        after = build_features(_sensor(changed))[FEATURES].iloc[:31]
        pd.testing.assert_frame_equal(before, after)

    def test_target_diambil_dari_masa_depan_sensor_yang_sama(self):
        data = pd.concat([_sensor(range(20)), _sensor(range(100, 120), name="S1_Rear_Top")])
        out = build_features(data)
        first = out[out["sensor"] == "S1_Front_Top"].reset_index(drop=True)
        self.assertEqual(first["target_30m"].iloc[0], 6)
        self.assertTrue(np.isnan(first["target_30m"].iloc[-1]))

    def test_grid_berlubang_ditolak(self):
        sensor = _sensor(range(10)).drop(index=4)
        with self.assertRaises(ValueError):
            sensor_features(sensor, sensor["timestamp"].iloc[0])


class SplitTest(unittest.TestCase):
    def test_tidak_ada_pengiriman_yang_dipakai_dua_kali(self):
        used = [s for shipments in SPLIT.values() for s in shipments]
        self.assertEqual(sorted(used), [1, 2, 3, 4, 5, 6])
        self.assertEqual([len(SPLIT[k]) for k in ("train", "validation", "test")], [4, 1, 1])

    def test_baris_terbagi_per_pengiriman(self):
        data = pd.concat([_sensor(range(5), shipment=s, name=f"S{s}_Front_Top") for s in range(1, 7)])
        parts = split_by_shipment(data)
        for name, part in parts.items():
            self.assertEqual(set(part["shipment"]), set(SPLIT[name]))
        self.assertEqual(sum(len(p) for p in parts.values()), len(data))

    def test_pengiriman_asing_ditolak(self):
        with self.assertRaises(ValueError):
            split_by_shipment(_sensor(range(3), shipment=7))


if __name__ == "__main__":
    unittest.main()
