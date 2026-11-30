# Prediksi suhu Dataset A (#58, #108)

Reproduksi: `python3 -m ml.scripts.run_train_forecast`

## Ringkasan set uji

| Horizon | MAE LightGBM | MAE persistence | MAE Newton | MAE excursion LightGBM | MAE excursion persistence | Target MAE (°C) | Dipakai |
|---|---|---|---|---|---|---|---|
| 30 menit | 0.173 | 0.236 | 0.226 | 0.254 | 0.266 | ≤ 0.5 (tercapai) | `lgbm-forecast-v1` |
| 60 menit | 0.298 | 0.419 | 0.406 | 0.413 | 0.416 | ≤ 1.0 (tercapai) | `lgbm-forecast-v1` |

Aturan (PRD §12.2): model dipakai hanya bila MAE keseluruhan pada set uji lebih kecil daripada kedua baseline; jika tidak, dipakai baseline terbaik.

- Horizon 30 menit, keseluruhan: MAE LightGBM 26.8% lebih kecil dari `baseline-persistence`, 23.5% lebih kecil dari `baseline-newton`.
- Horizon 30 menit, excursion: MAE LightGBM 4.4% lebih kecil dari `baseline-persistence`, 5.3% lebih kecil dari `baseline-newton`.
- Horizon 60 menit, keseluruhan: MAE LightGBM 29.0% lebih kecil dari `baseline-persistence`, 26.6% lebih kecil dari `baseline-newton`.
- Horizon 60 menit, excursion: MAE LightGBM 0.8% lebih kecil dari `baseline-persistence`, 4.7% lebih kecil dari `baseline-newton`.

Catatan: pada horizon 30 menit, 60 menit, kedua baseline juga memenuhi target MAE, sehingga tercapainya target belum menunjukkan nilai tambah model. Pembandingnya adalah baseline.

## Data dan split

| Split | Pengiriman | Baris berfitur |
|---|---|---|
| train | 1, 2, 3, 4 | 52476 |
| validation | 5 | 19443 |
| test | 6 | 10340 |

Split kronologis per pengiriman. Hyperparameter, himpunan fitur, dan jendela Newton dipilih pada validasi. Keluaran emulator tidak dipakai (PRD §12.4).

## Horizon 30 menit

- Himpunan fitur terpilih: **dengan posisi** (20 fitur).
- Parameter: objective `regression_l1`, num_leaves 63, min_data_in_leaf 50, 341 putaran.
- Jendela Newton terpilih: 30 menit.
- σ residual validasi (`lgbm-forecast-v1`): 0.668 °C (dipakai #62).

### Uji (pengiriman 6)

| Segmen | Model | Baris | MAE (°C) | RMSE (°C) |
|---|---|---|---|---|
| keseluruhan | `lgbm-forecast-v1` | 10286 | 0.173 | 0.911 |
| keseluruhan | `baseline-persistence` | 10286 | 0.236 | 1.205 |
| keseluruhan | `baseline-newton` | 10286 | 0.226 | 1.199 |
| excursion | `lgbm-forecast-v1` | 1186 | 0.254 | 0.476 |
| excursion | `baseline-persistence` | 1186 | 0.266 | 0.482 |
| excursion | `baseline-newton` | 1186 | 0.268 | 0.499 |
| rantai dingin stabil | `lgbm-forecast-v1` | 8777 | 0.054 | 0.119 |
| rantai dingin stabil | `baseline-persistence` | 8777 | 0.069 | 0.194 |
| rantai dingin stabil | `baseline-newton` | 8777 | 0.064 | 0.167 |
| prapendinginan | `lgbm-forecast-v1` | 323 | 3.092 | 5.018 |
| prapendinginan | `baseline-persistence` | 323 | 4.661 | 6.662 |
| prapendinginan | `baseline-newton` | 323 | 4.477 | 6.639 |

### Validasi (pengiriman 5)

| Segmen | Model | Baris | MAE (°C) | RMSE (°C) |
|---|---|---|---|---|
| keseluruhan | `lgbm-forecast-v1` | 19383 | 0.108 | 0.668 |
| keseluruhan | `baseline-persistence` | 19383 | 0.135 | 0.872 |
| keseluruhan | `baseline-newton` | 19383 | 0.129 | 0.857 |
| excursion | `lgbm-forecast-v1` | 1796 | 0.189 | 0.511 |
| excursion | `baseline-persistence` | 1796 | 0.176 | 0.536 |
| excursion | `baseline-newton` | 1796 | 0.178 | 0.547 |
| rantai dingin stabil | `lgbm-forecast-v1` | 17257 | 0.043 | 0.124 |
| rantai dingin stabil | `baseline-persistence` | 17257 | 0.046 | 0.158 |
| rantai dingin stabil | `baseline-newton` | 17257 | 0.044 | 0.145 |
| prapendinginan | `lgbm-forecast-v1` | 330 | 3.078 | 4.900 |
| prapendinginan | `baseline-persistence` | 330 | 4.577 | 6.463 |
| prapendinginan | `baseline-newton` | 330 | 4.327 | 6.360 |

![Contoh prediksi 30 menit](figures/dataset_a_forecast_30m.png)

## Horizon 60 menit

- Himpunan fitur terpilih: **tanpa posisi** (18 fitur).
- Parameter: objective `regression_l1`, num_leaves 31, min_data_in_leaf 50, 127 putaran.
- Jendela Newton terpilih: 30 menit.
- σ residual validasi (`lgbm-forecast-v1`): 1.047 °C (dipakai #62).

### Uji (pengiriman 6)

| Segmen | Model | Baris | MAE (°C) | RMSE (°C) |
|---|---|---|---|---|
| keseluruhan | `lgbm-forecast-v1` | 10232 | 0.298 | 1.448 |
| keseluruhan | `baseline-persistence` | 10232 | 0.419 | 1.983 |
| keseluruhan | `baseline-newton` | 10232 | 0.406 | 1.951 |
| excursion | `lgbm-forecast-v1` | 1214 | 0.413 | 0.665 |
| excursion | `baseline-persistence` | 1214 | 0.416 | 0.661 |
| excursion | `baseline-newton` | 1214 | 0.433 | 0.702 |
| rantai dingin stabil | `lgbm-forecast-v1` | 8695 | 0.083 | 0.162 |
| rantai dingin stabil | `baseline-persistence` | 8695 | 0.109 | 0.292 |
| rantai dingin stabil | `baseline-newton` | 8695 | 0.102 | 0.257 |
| prapendinginan | `lgbm-forecast-v1` | 323 | 5.640 | 8.004 |
| prapendinginan | `baseline-persistence` | 323 | 8.779 | 10.982 |
| prapendinginan | `baseline-newton` | 323 | 8.477 | 10.814 |

### Validasi (pengiriman 5)

| Segmen | Model | Baris | MAE (°C) | RMSE (°C) |
|---|---|---|---|---|
| keseluruhan | `lgbm-forecast-v1` | 19323 | 0.172 | 1.049 |
| keseluruhan | `baseline-persistence` | 19323 | 0.230 | 1.420 |
| keseluruhan | `baseline-newton` | 19323 | 0.222 | 1.396 |
| excursion | `lgbm-forecast-v1` | 1815 | 0.280 | 0.661 |
| excursion | `baseline-persistence` | 1815 | 0.275 | 0.685 |
| excursion | `baseline-newton` | 1815 | 0.276 | 0.705 |
| rantai dingin stabil | `lgbm-forecast-v1` | 17178 | 0.059 | 0.160 |
| rantai dingin stabil | `baseline-persistence` | 17178 | 0.068 | 0.223 |
| rantai dingin stabil | `baseline-newton` | 17178 | 0.066 | 0.207 |
| prapendinginan | `lgbm-forecast-v1` | 330 | 5.455 | 7.795 |
| prapendinginan | `baseline-persistence` | 330 | 8.409 | 10.627 |
| prapendinginan | `baseline-newton` | 330 | 8.070 | 10.448 |

![Contoh prediksi 60 menit](figures/dataset_a_forecast_60m.png)

## Artefak dan pemakaian

| Berkas | Isi |
|---|---|
| `ml/models/forecast/lgbm_30m.txt` | Booster LightGBM horizon 30 menit |
| `ml/models/forecast/lgbm_60m.txt` | Booster LightGBM horizon 60 menit |
| `ml/models/forecast/metadata.json` | `model_version`, fitur, parameter, metrik, hash data |
| `ml/forecast/predict.py` | `ForecastModel.forecast()` menghasilkan baris tabel `forecasts` |

Contoh: `python3 -m ml.scripts.run_forecast --sensor S6_Middle_Top`

Perangkat KRIO tidak mengirim posisi sensor, sehingga fitur posisi kosong saat inferensi:

| Horizon | model_version | MAE uji dengan posisi | MAE uji tanpa posisi | MAE persistence |
|---|---|---|---|---|
| 30 menit | `lgbm-forecast-v1` | 0.173 | 0.175 | 0.236 |
| 60 menit | `lgbm-forecast-v1` | 0.298 | 0.298 | 0.419 |

Bila riwayat kurang dari 60 menit, keluaran memakai `baseline-persistence`.

## Bahan slide

- Metrik 30 menit (`lgbm-forecast-v1`, uji pengiriman 6): MAE 0.173 °C, persistence 0.236 °C; segmen excursion 0.254 °C dibanding 0.266 °C.
- Metrik 60 menit (`lgbm-forecast-v1`, uji pengiriman 6): MAE 0.298 °C, persistence 0.419 °C; segmen excursion 0.413 °C dibanding 0.416 °C.
- Kontribusi: pembersihan 52 sensor Dataset A, split per pengiriman tanpa kebocoran, dua baseline wajib, dan inferensi dengan `model_version` pada setiap hasil.
- Limitasi: 6 pengiriman stroberi di Amerika Serikat, satu pengiriman uji, keunggulan di segmen excursion tipis, belum diuji pada pengiriman ikan.

## Limitasi

- Hanya 6 pengiriman; validasi dan uji masing-masing satu pengiriman, sehingga angka dapat berubah banyak bila pengiriman lain yang diuji.
- Rata-rata keseluruhan didominasi periode stabil; baca juga baris segmen excursion.
- Data stroberi di Amerika Serikat. Dasar pemakaiannya adalah fisika boks berpendingin (PRD §12.1), belum diuji pada pengiriman ikan.
- Sensor berinterval 10 menit mengulang nilai pada grid 5 menit.
- Posisi sensor tidak tersedia pada perangkat KRIO saat ini.
