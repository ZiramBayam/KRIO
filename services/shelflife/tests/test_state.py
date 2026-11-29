import unittest
from datetime import datetime, timedelta, timezone

from shelflife.kinetics import KineticParams
from shelflife.state import compute_state

START = datetime(2026, 12, 1, tzinfo=timezone.utc)
FISH = KineticParams()


def readings(temp, hours):
    return [(START + timedelta(hours=h), temp) for h in range(hours + 1)]


def forecast(temp, version="lgbm-forecast-v1"):
    return [
        {"horizon_min": horizon, "predicted_c": temp, "model_version": version}
        for horizon in (30, 60)
    ]


class KeadaanTest(unittest.TestCase):
    def test_tanpa_pembacaan(self):
        self.assertIsNone(compute_state([], FISH))

    def test_nol_derajat_menghabiskan_sepersepuluh_umur_per_hari(self):
        state = compute_state(readings(0.0, 24), FISH)
        self.assertAlmostEqual(state.remaining_pct, 90.0)
        self.assertAlmostEqual(state.mkt_c, 0.0, places=6)
        self.assertEqual(state.updated_at, START + timedelta(hours=24))
        self.assertIsNone(state.projected_pct_60m)

    def test_proyeksi_memakai_suhu_prediksi(self):
        cool = compute_state(readings(2.0, 5), FISH, forecast(2.0))
        warm = compute_state(readings(2.0, 5), FISH, forecast(10.0))
        self.assertLess(warm.projected_pct_60m, cool.projected_pct_60m)
        self.assertLess(cool.projected_pct_60m, cool.remaining_pct)
        self.assertEqual(cool.projection_model_version, "lgbm-forecast-v1")

    def test_pembacaan_tidak_berurutan_memberi_hasil_sama(self):
        data = readings(3.0, 6)
        self.assertEqual(compute_state(data[::-1], FISH), compute_state(data, FISH))

    def test_tanpa_horizon_60_menit_tidak_ada_proyeksi(self):
        state = compute_state(readings(2.0, 2), FISH, forecast(2.0)[:1])
        self.assertIsNone(state.projected_pct_60m)


if __name__ == "__main__":
    unittest.main()
