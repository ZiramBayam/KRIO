---
title: Komponen AI
---

# Komponen AI

[← Dokumentasi]({{ '/dokumentasi/' | relative_url }})

KRIO memiliki empat komponen kecerdasan: prakiraan suhu, deteksi anomali, estimasi umur simpan, dan klasifikasi kesegaran ikan. Halaman ini memuat cara kerja, data, dan hasilnya, termasuk yang belum memenuhi target.

## Prinsip

- **Pembagian per pengiriman.** Data dibagi berdasarkan pengiriman, bukan acak per baris, karena pembagian acak pada deret waktu membocorkan masa depan ke data latih.
- **Baseline wajib.** Model prakiraan dipakai hanya bila mengalahkan *persistence* dan *Newton cooling* pada set uji.
- **Anti-sirkularitas.** Keluaran emulator tidak pernah dipakai melatih atau menguji model.
- **Lapisan produk dipisah.** Model suhu memprediksi fisika boks. Sifat spesifik ikan hanya masuk lewat parameter kinetika pada model umur simpan, sehingga dapat diganti tanpa melatih ulang.

## 1. Prakiraan suhu

**Data.** Dataset A: *A Time-Temperature Dataset for the Strawberry Cold Chain* (Abdella, Brecht, Uysal; CC BY 4.0), enam pengiriman nyata dengan 54 titik ukur. Data stroberi sah dipakai karena model memprediksi suhu di dalam boks, yaitu fisika perpindahan panas wadah berpendingin yang tidak bergantung pada biologi produk.

**Model.** LightGBM, satu model per horizon (30 dan 60 menit), objective `regression_l1`. Fitur (20): suhu saat ini, lag 5–60 menit, rata-rata dan simpangan baku bergerak 15/30/60 menit, laju perubahan, menit sejak pengiriman mulai, jam siklik (sin/cos), dan posisi sensor.

| Split | Pengiriman |
|---|---|
| Latih | 1–4 |
| Validasi | 5 |
| Uji | 6 (tidak disentuh sampai evaluasi akhir) |

**Hasil pada set uji** (versi `lgbm-forecast-v1`):

| Horizon | MAE LightGBM | MAE persistence | MAE Newton | Target MAE |
|---|---|---|---|---|
| 30 menit | 0,173 °C | 0,236 °C | 0,226 °C | ≤ 0,5 °C, tercapai |
| 60 menit | 0,298 °C | 0,419 °C | 0,406 °C | ≤ 1,0 °C, tercapai |

Pada segmen excursion keunggulannya tipis: MAE 0,254 dibanding 0,266 untuk persistence pada 30 menit, dan 0,413 dibanding 0,416 pada 60 menit. Kedua baseline juga memenuhi target MAE, jadi nilai tambah model diukur dari selisih terhadap baseline. Laporan lengkap: [`dataset_a_forecast.md`](https://github.com/ZiramBayam/KRIO/blob/main/ml/reports/dataset_a_forecast.md).

![Prakiraan 30 menit pada set uji]({{ '/ml/reports/figures/dataset_a_forecast_30m.png' | relative_url }})

### Waktu peringatan dini

Diukur pada sembilan pencatat suhu pengiriman 6 (14 kejadian, yaitu transisi dari ≤4 °C ke >4 °C):

| Metode | Kejadian dengan lead ≥30 menit | Alarm palsu per minggu-perangkat |
|---|---|---|
| Model produksi | 0,0% | 0,00 |
| Persistence | 0,0% | 0,00 |
| Newton | 7,1% | 0,00 |
| Tren linear 15 menit | 42,9% | 7,08 |

Target PRD (≥70% kejadian dengan lead ≥30 menit) **tidak tercapai**. Target alarm palsu (≤1 per minggu-perangkat) tercapai. Kandidat hibrida (prakiraan produksi dipadukan proyeksi tren) menaikkan hasil ke 42,9% tetapi menambah alarm palsu, dan masih perlu diukur ulang pada pengiriman independen. Rinciannya di [`lead_time.md`](https://github.com/ZiramBayam/KRIO/blob/main/ml/reports/lead_time.md).

## 2. Deteksi anomali

Residual `r(t) = T_terukur − T_prakiraan` (prakiraan 30 menit sebelumnya) dinilai dengan ambang 3σ, dengan σ residual validasi 0,668 °C, lalu CUSUM untuk membedakan pola:

| Pola | Hasil |
|---|---|
| Lonjakan kurang dari 15 menit lalu kembali normal | `PINTU_DIBUKA` (info) |
| 3σ terlampaui 20 menit atau lebih dan CUSUM naik | `KEGAGALAN_PENDINGIN` (critical) |
| 15–20 menit | Zona abu-abu, tidak diputuskan |

Ambang dikalibrasi pada Dataset B, *Numenta Anomaly Benchmark* kategori `realKnownCause`, yang memiliki anotasi kegagalan sistem berlabel. Hasil kalibrasi: [`anomaly_calibration.md`](https://github.com/ZiramBayam/KRIO/blob/main/ml/reports/anomaly_calibration.md). Deteksi ini memerlukan `lightgbm` dan `pandas`. Bila tidak tersedia, pemindaian ambang dan offline tetap berjalan.

## 3. Estimasi umur simpan

Laju degradasi mutu mengikuti persamaan Arrhenius:

```text
k(T) = k_ref · exp[ −(Ea/R) · (1/T − 1/T_ref) ]      k_ref = 1 / SL_ref
D(t) = ∫ k(T(τ)) dτ                                  D = 1 → umur simpan habis
Sisa umur simpan (%) = max(0, (1 − D) × 100)
```

Nilai awal untuk ikan segar: `Ea` = 60 kJ/mol (rentang literatur 49–84 kJ/mol), `T_ref` = 273,15 K, `SL_ref` = 240 jam. Parameter dibaca dari tabel `products`, jadi tidak ada nilai produk yang tertanam di kode. Integral dihitung dengan aturan trapesium atas pembacaan diskrit, dan suhu hasil prakiraan dipakai untuk memproyeksikan 60 menit ke depan.

Angka ini estimasi dari parameter literatur dan **belum dikalibrasi secara lokal**. Laporan compliance memakai Mean Kinetic Temperature sesuai USP General Chapter 1079.2.

## 4. Kesegaran ikan (computer vision)

**Model `cv-eye-v4`.** DINOv2 ViT-B/14 pretrained yang dibekukan, ditambah regresi logistik (769 angka yang dilatih). Masukannya foto close-up satu mata ikan, dan hanya lingkaran di tengah foto yang dibaca. Keluarannya peluang `tidak_segar`: 0,5 ke atas berarti tidak segar, dan di bawah 0,7 keyakinan ditandai "kurang yakin".

**Data latih.** Mata pada Dataset C periode 2 dan 3 (3.915 foto, 1.146 tidak segar). Periode 1, Dataset D, dan MFED tidak dipakai melatih.

**Pemilihan.** Dari sekitar 1.100 model yang dicoba (susunan data latih, jenis ciri, dan pengklasifikasi), tiap model diuji pada semua dataset yang tidak ikut melatihnya. `cv-eye-v4` dipilih karena skornya tertinggi pada tiga dataset penguji dan kepala klasifikasinya sederhana sehingga kecil kemungkinan menghafal. Keputusan ini berkeyakinan sedang.

**Hasil pada data yang tidak ikut melatih** (ambang 0,5 ditetapkan sebelum uji):

| Ujian | Foto | Akurasi | Macro-F1 | AUC |
|---|---|---|---|---|
| C gelombang 1 | 475 | 66,9% | 0,610 | 0,706 |
| D (mata) | 2.503 | 74,6% | 0,682 | 0,775 |
| MFED | 4.052 | 60,3% | 0,581 | 0,616 |
| Dataset mata baru | 814 | 50,1% | 0,442 | 0,519 |

**Cara membaca hasil ini.**

- Kinerjanya sedang dan turun pada sumber foto yang asing (dataset baru: macro-F1 0,442). Karena itu, keluaran di antarmuka disebut **indikasi**, bukan kepastian atau penentu keamanan pangan.
- Label berasal dari lama simpan (C, MFED), skor organoleptik per spesies-hari (D), dan nama folder (dataset baru, belum terverifikasi). Model belum divalidasi dengan uji organoleptik maupun foto pengguna KRIO.
- Hanya mata ikan yang dinilai, bukan insang atau tekstur daging.
- Skor model teratas dari sekitar 1.100 kandidat sedikit optimistis karena dipilih dengan ujian yang sama.

Dokumen lengkap: [README model final](https://github.com/ZiramBayam/KRIO/blob/main/ml/models/cv/final/README.md) dan [studi lintas dataset](https://github.com/ZiramBayam/KRIO/blob/main/ml/reports/cross_dataset/README.md). Di layanan, berkas ONNX dimuat dari `KRIO_FRESHNESS_MODEL` dan dipakai hanya bila SHA-256-nya cocok dengan metadata model aktif. Bila tidak, foto tetap disimpan tanpa klasifikasi.

## Mereproduksi

Dependensi ML ada di `ml/requirements.txt`. Skrip berada di `ml/scripts/` dan notebook di `ml/notebooks/` (nomor 01 sampai 29). Contoh:

```bash
python3 -m ml.scripts.run_train_forecast
PYTHONPATH=.:services python -m ml.scripts.eval_lead_time
```
