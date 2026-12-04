# Kalibrasi detektor residual + CUSUM (#62, F4)

Reproduksi: `PYTHONPATH=.:services python3 -m ml.scripts.run_calibration_forecast`

Residual: r(t) = T terukur(t) − prediksi yang diterbitkan 30 menit sebelumnya (`lgbm-forecast-v1`).
Data kalibrasi: NAB `machine_temperature_system_failure.csv` (22683 baris, 4 window berlabel).

## Parameter terpilih

| Parameter | Nilai | Sumber |
|---|---|---|
| σ validasi | 0.1242 °C | residual validasi Dataset A, kondisi stabil (17257 baris) |
| σ dipakai | 0.3 °C | max(σ validasi, derau sensor 0.3 °C) |
| Pengali σ | 3.5 | grid NAB |
| Pintu dibuka: durasi < | 15 menit | grid NAB |
| Kegagalan pendingin: durasi ≥ | 20 menit | grid NAB |
| k | 0.15 °C (0.5σ) | grid NAB |

Ambang simpangan: 3.5 × 0.3 = 1.050 °C. Disimpan di `services/alerting/anomaly_config.json` dan dapat diubah tanpa mengubah kode.

Aturan pemilihan: window terdeteksi terbanyak, lalu alarm kritis di luar window paling sedikit, lalu paling dekat dengan nilai awal PRD (3σ, 15 menit, 20 menit).

## Perbandingan

| Residual | σ NAB (°C) | Pengali | Pintu < (menit) | Gagal ≥ (menit) | k/σ | Window terdeteksi | Alarm kritis | Di luar window | Di luar window per minggu | Event pintu |
|---|---|---|---|---|---|---|---|---|---|---|
| `lgbm-forecast-v1`, nilai PRD | 1.341 | 3.0 | 15 | 20 | 0.5 | 4/4 | 32 | 25 | 2.22 | 57 |
| `baseline-persistence`, nilai PRD | 1.215 | 3.0 | 15 | 20 | 0.5 | 4/4 | 26 | 21 | 1.87 | 48 |
| `lgbm-forecast-v1`, terpilih | 1.341 | 3.5 | 15 | 20 | 0.5 | 4/4 | 27 | 21 | 1.87 | 36 |
| `baseline-persistence`, terpilih | 1.215 | 3.5 | 15 | 20 | 0.5 | 4/4 | 24 | 19 | 1.69 | 35 |

## Validasi leave-one-window-out

Empat blok waktu dipisahkan di tengah jarak antara window berlabel. Setiap giliran memilih parameter dan σ dari tiga blok lalu menilai satu blok tersisa dengan latar normalnya. Alarm dihitung tepat pada waktu terbitnya. Precision adalah alarm kritis di dalam window dibagi seluruh alarm kritis, dengan nilai 0 bila tidak ada alarm. Recall adalah proporsi window uji dengan minimal satu alarm di dalam label. Rata-rata diberikan per fold.

| Window uji (UTC) | σ latih | Pengali | Pintu < | Gagal ≥ | k/σ | Alarm kritis | Di dalam label | Precision | Recall |
|---|---|---|---|---|---|---|---|---|---|
| 2013-12-10 06:25:00 – 2013-12-12 05:35:00 | 1.350 | 3.5 | 15.0 | 20.0 | 0.5 | 4 | 1 | 0.250 | 1.000 |
| 2013-12-15 17:50:00 – 2013-12-17 17:00:00 | 1.362 | 3.5 | 15.0 | 20.0 | 0.5 | 8 | 2 | 0.250 | 1.000 |
| 2014-01-27 14:20:00 – 2014-01-29 13:30:00 | 1.359 | 5.0 | 15.0 | 25.0 | 0.5 | 3 | 0 | 0.000 | 0.000 |
| 2014-02-07 14:55:00 – 2014-02-09 14:05:00 | 1.331 | 3.5 | 15.0 | 20.0 | 0.5 | 5 | 1 | 0.200 | 1.000 |
| **Rata-rata** |  |  |  |  |  |  |  | **0.175** | **0.750** |

**Precision 0.175 di bawah target 0,8. Recall 0.750.** Hanya ada empat window pada satu seri NAB. Hasil ini belum mengukur kinerja pada boks ikan di lapangan.

Konfigurasi produksi tetap 3.5σ, pintu <15 menit, gagal ≥20 menit, k=0.15 °C.

## Grid model prediksi

| Residual | σ NAB (°C) | Pengali | Pintu < (menit) | Gagal ≥ (menit) | k/σ | Window terdeteksi | Alarm kritis | Di luar window | Di luar window per minggu | Event pintu |
|---|---|---|---|---|---|---|---|---|---|---|
| `lgbm-forecast-v1` | 1.341 | 2.0 | 10 | 20 | 0.5 | 4/4 | 53 | 39 | 3.47 | 164 |
| `lgbm-forecast-v1` | 1.341 | 2.0 | 10 | 20 | 1.0 | 4/4 | 53 | 39 | 3.47 | 164 |
| `lgbm-forecast-v1` | 1.341 | 2.0 | 10 | 25 | 0.5 | 4/4 | 47 | 36 | 3.20 | 164 |
| `lgbm-forecast-v1` | 1.341 | 2.0 | 10 | 25 | 1.0 | 4/4 | 47 | 36 | 3.20 | 164 |
| `lgbm-forecast-v1` | 1.341 | 2.0 | 10 | 30 | 0.5 | 4/4 | 45 | 35 | 3.11 | 164 |
| `lgbm-forecast-v1` | 1.341 | 2.0 | 10 | 30 | 1.0 | 4/4 | 45 | 35 | 3.11 | 164 |
| `lgbm-forecast-v1` | 1.341 | 2.0 | 15 | 20 | 0.5 | 4/4 | 53 | 39 | 3.47 | 204 |
| `lgbm-forecast-v1` | 1.341 | 2.0 | 15 | 20 | 1.0 | 4/4 | 53 | 39 | 3.47 | 204 |
| `lgbm-forecast-v1` | 1.341 | 2.0 | 15 | 25 | 0.5 | 4/4 | 47 | 36 | 3.20 | 204 |
| `lgbm-forecast-v1` | 1.341 | 2.0 | 15 | 25 | 1.0 | 4/4 | 47 | 36 | 3.20 | 204 |
| `lgbm-forecast-v1` | 1.341 | 2.0 | 15 | 30 | 0.5 | 4/4 | 45 | 35 | 3.11 | 204 |
| `lgbm-forecast-v1` | 1.341 | 2.0 | 15 | 30 | 1.0 | 4/4 | 45 | 35 | 3.11 | 204 |
| `lgbm-forecast-v1` | 1.341 | 2.5 | 10 | 20 | 0.5 | 4/4 | 42 | 31 | 2.76 | 90 |
| `lgbm-forecast-v1` | 1.341 | 2.5 | 10 | 20 | 1.0 | 4/4 | 42 | 31 | 2.76 | 90 |
| `lgbm-forecast-v1` | 1.341 | 2.5 | 10 | 25 | 0.5 | 4/4 | 36 | 27 | 2.40 | 90 |
| `lgbm-forecast-v1` | 1.341 | 2.5 | 10 | 25 | 1.0 | 4/4 | 36 | 27 | 2.40 | 90 |
| `lgbm-forecast-v1` | 1.341 | 2.5 | 10 | 30 | 0.5 | 4/4 | 32 | 24 | 2.13 | 90 |
| `lgbm-forecast-v1` | 1.341 | 2.5 | 10 | 30 | 1.0 | 4/4 | 32 | 24 | 2.13 | 90 |
| `lgbm-forecast-v1` | 1.341 | 2.5 | 15 | 20 | 0.5 | 4/4 | 42 | 31 | 2.76 | 114 |
| `lgbm-forecast-v1` | 1.341 | 2.5 | 15 | 20 | 1.0 | 4/4 | 42 | 31 | 2.76 | 114 |
| `lgbm-forecast-v1` | 1.341 | 2.5 | 15 | 25 | 0.5 | 4/4 | 36 | 27 | 2.40 | 114 |
| `lgbm-forecast-v1` | 1.341 | 2.5 | 15 | 25 | 1.0 | 4/4 | 36 | 27 | 2.40 | 114 |
| `lgbm-forecast-v1` | 1.341 | 2.5 | 15 | 30 | 0.5 | 4/4 | 32 | 24 | 2.13 | 114 |
| `lgbm-forecast-v1` | 1.341 | 2.5 | 15 | 30 | 1.0 | 4/4 | 32 | 24 | 2.13 | 114 |
| `lgbm-forecast-v1` | 1.341 | 3.0 | 10 | 20 | 0.5 | 4/4 | 32 | 25 | 2.22 | 44 |
| `lgbm-forecast-v1` | 1.341 | 3.0 | 10 | 20 | 1.0 | 4/4 | 32 | 25 | 2.22 | 44 |
| `lgbm-forecast-v1` | 1.341 | 3.0 | 10 | 25 | 0.5 | 4/4 | 27 | 21 | 1.87 | 44 |
| `lgbm-forecast-v1` | 1.341 | 3.0 | 10 | 25 | 1.0 | 4/4 | 27 | 21 | 1.87 | 44 |
| `lgbm-forecast-v1` | 1.341 | 3.0 | 10 | 30 | 0.5 | 4/4 | 26 | 21 | 1.87 | 44 |
| `lgbm-forecast-v1` | 1.341 | 3.0 | 10 | 30 | 1.0 | 4/4 | 26 | 21 | 1.87 | 44 |
| `lgbm-forecast-v1` | 1.341 | 3.0 | 15 | 20 | 0.5 | 4/4 | 32 | 25 | 2.22 | 57 |
| `lgbm-forecast-v1` | 1.341 | 3.0 | 15 | 20 | 1.0 | 4/4 | 32 | 25 | 2.22 | 57 |
| `lgbm-forecast-v1` | 1.341 | 3.0 | 15 | 25 | 0.5 | 4/4 | 27 | 21 | 1.87 | 57 |
| `lgbm-forecast-v1` | 1.341 | 3.0 | 15 | 25 | 1.0 | 4/4 | 27 | 21 | 1.87 | 57 |
| `lgbm-forecast-v1` | 1.341 | 3.0 | 15 | 30 | 0.5 | 4/4 | 26 | 21 | 1.87 | 57 |
| `lgbm-forecast-v1` | 1.341 | 3.0 | 15 | 30 | 1.0 | 4/4 | 26 | 21 | 1.87 | 57 |
| `lgbm-forecast-v1` | 1.341 | 3.5 | 10 | 20 | 0.5 | 4/4 | 27 | 21 | 1.87 | 28 |
| `lgbm-forecast-v1` | 1.341 | 3.5 | 10 | 20 | 1.0 | 4/4 | 27 | 21 | 1.87 | 28 |
| `lgbm-forecast-v1` | 1.341 | 3.5 | 10 | 25 | 0.5 | 3/4 | 22 | 18 | 1.60 | 28 |
| `lgbm-forecast-v1` | 1.341 | 3.5 | 10 | 25 | 1.0 | 3/4 | 22 | 18 | 1.60 | 28 |
| `lgbm-forecast-v1` | 1.341 | 3.5 | 10 | 30 | 0.5 | 3/4 | 22 | 18 | 1.60 | 28 |
| `lgbm-forecast-v1` | 1.341 | 3.5 | 10 | 30 | 1.0 | 3/4 | 22 | 18 | 1.60 | 28 |
| `lgbm-forecast-v1` | 1.341 | 3.5 | 15 | 20 | 0.5 | 4/4 | 27 | 21 | 1.87 | 36 |
| `lgbm-forecast-v1` | 1.341 | 3.5 | 15 | 20 | 1.0 | 4/4 | 27 | 21 | 1.87 | 36 |
| `lgbm-forecast-v1` | 1.341 | 3.5 | 15 | 25 | 0.5 | 3/4 | 22 | 18 | 1.60 | 36 |
| `lgbm-forecast-v1` | 1.341 | 3.5 | 15 | 25 | 1.0 | 3/4 | 22 | 18 | 1.60 | 36 |
| `lgbm-forecast-v1` | 1.341 | 3.5 | 15 | 30 | 0.5 | 3/4 | 22 | 18 | 1.60 | 36 |
| `lgbm-forecast-v1` | 1.341 | 3.5 | 15 | 30 | 1.0 | 3/4 | 22 | 18 | 1.60 | 36 |
| `lgbm-forecast-v1` | 1.341 | 4.0 | 10 | 20 | 0.5 | 3/4 | 22 | 18 | 1.60 | 18 |
| `lgbm-forecast-v1` | 1.341 | 4.0 | 10 | 20 | 1.0 | 3/4 | 22 | 18 | 1.60 | 18 |
| `lgbm-forecast-v1` | 1.341 | 4.0 | 10 | 25 | 0.5 | 3/4 | 21 | 17 | 1.51 | 18 |
| `lgbm-forecast-v1` | 1.341 | 4.0 | 10 | 25 | 1.0 | 3/4 | 21 | 17 | 1.51 | 18 |
| `lgbm-forecast-v1` | 1.341 | 4.0 | 10 | 30 | 0.5 | 3/4 | 18 | 14 | 1.24 | 18 |
| `lgbm-forecast-v1` | 1.341 | 4.0 | 10 | 30 | 1.0 | 3/4 | 18 | 14 | 1.24 | 18 |
| `lgbm-forecast-v1` | 1.341 | 4.0 | 15 | 20 | 0.5 | 3/4 | 22 | 18 | 1.60 | 27 |
| `lgbm-forecast-v1` | 1.341 | 4.0 | 15 | 20 | 1.0 | 3/4 | 22 | 18 | 1.60 | 27 |
| `lgbm-forecast-v1` | 1.341 | 4.0 | 15 | 25 | 0.5 | 3/4 | 21 | 17 | 1.51 | 27 |
| `lgbm-forecast-v1` | 1.341 | 4.0 | 15 | 25 | 1.0 | 3/4 | 21 | 17 | 1.51 | 27 |
| `lgbm-forecast-v1` | 1.341 | 4.0 | 15 | 30 | 0.5 | 3/4 | 18 | 14 | 1.24 | 27 |
| `lgbm-forecast-v1` | 1.341 | 4.0 | 15 | 30 | 1.0 | 3/4 | 18 | 14 | 1.24 | 27 |
| `lgbm-forecast-v1` | 1.341 | 5.0 | 10 | 20 | 0.5 | 3/4 | 16 | 12 | 1.07 | 4 |
| `lgbm-forecast-v1` | 1.341 | 5.0 | 10 | 20 | 1.0 | 3/4 | 16 | 12 | 1.07 | 4 |
| `lgbm-forecast-v1` | 1.341 | 5.0 | 10 | 25 | 0.5 | 3/4 | 15 | 11 | 0.98 | 4 |
| `lgbm-forecast-v1` | 1.341 | 5.0 | 10 | 25 | 1.0 | 3/4 | 15 | 11 | 0.98 | 4 |
| `lgbm-forecast-v1` | 1.341 | 5.0 | 10 | 30 | 0.5 | 2/4 | 12 | 9 | 0.80 | 4 |
| `lgbm-forecast-v1` | 1.341 | 5.0 | 10 | 30 | 1.0 | 2/4 | 12 | 9 | 0.80 | 4 |
| `lgbm-forecast-v1` | 1.341 | 5.0 | 15 | 20 | 0.5 | 3/4 | 16 | 12 | 1.07 | 8 |
| `lgbm-forecast-v1` | 1.341 | 5.0 | 15 | 20 | 1.0 | 3/4 | 16 | 12 | 1.07 | 8 |
| `lgbm-forecast-v1` | 1.341 | 5.0 | 15 | 25 | 0.5 | 3/4 | 15 | 11 | 0.98 | 8 |
| `lgbm-forecast-v1` | 1.341 | 5.0 | 15 | 25 | 1.0 | 3/4 | 15 | 11 | 0.98 | 8 |
| `lgbm-forecast-v1` | 1.341 | 5.0 | 15 | 30 | 0.5 | 2/4 | 12 | 9 | 0.80 | 8 |
| `lgbm-forecast-v1` | 1.341 | 5.0 | 15 | 30 | 1.0 | 2/4 | 12 | 9 | 0.80 | 8 |

## Penyesuaian inferensi untuk boks yang sudah dingin

Pada Dataset A pengiriman mulai dari suhu panen lalu didinginkan, sehingga model memprediksi pendinginan pada pengiriman yang baru dimulai walau boks sudah dingin. Distribusi ikan segar umumnya berangkat dengan es, tetapi ada juga muatan yang masih hangat. Karena itu aturannya mengikuti pengukuran: bila suhu pada jam pertama sudah ≤ 10 °C, waktu sejak mulai diperlakukan minimal 24 jam; bila tidak, dipakai apa adanya. Semua sensor Dataset A mulai di atas ambang tersebut, sehingga evaluasi #108 tidak berubah.

Dampak bila batas itu dikenakan pada baris rantai dingin Dataset A (MAE, °C):

| Horizon | Split | Tanpa batas | Dengan batas | Persistence |
|---|---|---|---|---|
| 30 menit | validation | 0.0572 | 0.0573 | 0.0585 |
| 30 menit | test | 0.0789 | 0.0802 | 0.0928 |
| 60 menit | validation | 0.0802 | 0.0824 | 0.0881 |
| 60 menit | test | 0.1233 | 0.1280 | 0.1467 |

Pada rantai dingin, selisih model dengan persistence jauh lebih kecil daripada angka keseluruhan #108, yang banyak ditopang fase prapendinginan.

Detektor residual hanya menilai bacaan setelah boks pernah mencapai batas suhu atas produk.

## Catatan

- Pengaruh k: tidak ada. Setiap titik dalam simpangan sudah di atas pengali × σ > k, sehingga CUSUM selalu naik selama simpangan positif. k tetap disimpan sesuai rumus PRD §12.3.
- σ Dataset A untuk seluruh baris validasi (termasuk prapendinginan dan excursion) adalah 0.680 °C; tidak dipakai karena membuat ambang tumpul.
- Model prediksi dilatih pada rantai dingin 0-35 °C, sedangkan suhu mesin NAB berada di luar ragam itu. NAB hanya dipakai memilih parameter tanpa satuan, dengan σ NAB sendiri.
- Pada NAB, residual model menghasilkan alarm di luar window lebih banyak daripada residual persistence (lihat tabel perbandingan). Residual model tetap dipakai sesuai PRD §12.3.
- Perbandingan eksplorasi dan grid di atas masih memakai seri penuh. Nilai validasi memakai empat blok uji bergiliran. Window yang panjang dapat mempermudah pencapaian recall.
- `ambient_temperature_system_failure.csv` tidak dipakai: interval 60 menit lebih panjang daripada durasi yang dikalibrasi.
- Batas bawah σ dari derau sensor adalah tambahan di luar rumus PRD §12.3, disetujui karena σ validasi lebih kecil daripada derau sensor sehingga detektor sering salah memicu. Naikkan `sensor_noise_c` dan `sigma_c` bila sensor lapangan lebih berderau.
