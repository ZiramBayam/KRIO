# Salinan hasil notebook yang dipakai produk final

Folder ini memuat salinan notebook dengan kolom output terisi, **hanya untuk notebook yang menghasilkan model atau data yang dipakai produk final**. Ada dua jalur: model visi komputer kesegaran ikan (`cv-eye-v4`) dan model peramalan suhu serta detektor anomali yang dipakai layanan pemantauan. Templat bersih (tanpa output) tetap di folder induk dan dipakai `push_kaggle` untuk menjalankan ulang.

Berkas `.ipynb` yang sudah dijalankan tidak bisa diunduh lewat Kaggle CLI. Karena itu isi output dibuat dari keluaran asli run, dan **tiap berkas menjelaskan sumbernya serta dipakai untuk model mana di sel pertama**.

## Jalur 1: kesegaran ikan dari foto mata (model final `cv-eye-v4`)

| Langkah | Salinan hasil | Sumber output | Yang ada di output |
|---|---|---|---|
| Persiapan dan EDA Dataset C (data latih) | `04_prepare_fish_eyes_hasil.ipynb` | log Kaggle | pembagian split dan kelas |
| Persiapan MFED (ujian) | `12_prepare_multisource_hasil.ipynb` | log Kaggle | jumlah foto dan mata terdeteksi |
| Ciri beku tambahan, termasuk `dinov2-mata` | `18_extract_more_hasil.ipynb` | log Kaggle | bentuk ciri tiap jenis |
| Ciri Dataset C periode 1 (ujian utama) | `25_extract_c1_hasil.ipynb` | log Kaggle | 475 foto, 34% tidak segar, bentuk ciri |
| Studi lintas dataset (pemilihan model) | [`ml/reports/cross_dataset/`](../../reports/cross_dataset/) | tabel hasil run | 1.126 model x 5 ujian |
| **Model final** | [`29_model_final_v4_hasil.ipynb`](29_model_final_v4_hasil.ipynb) | log, kartu, prediksi, dan gambar run | semua output sel termasuk plot |

## Jalur 2: peramalan suhu dan peringatan anomali (layanan `services/shelflife` dan `services/alerting`)

| Notebook | Salinan hasil | Dataset / model | Dipakai di produk |
|---|---|---|---|
| 01 EDA Dataset A | `01_eda_dataset_a_hasil.ipynb` | Dataset A (suhu rantai dingin stroberi, 52 berkas sensor); menghasilkan `strawberry_5min.csv` | data latih model prediksi suhu |
| 02 Pelatihan prediksi suhu | `02_train_forecast_hasil.ipynb` | model **`lgbm-forecast-v1`** (LightGBM, 30 dan 60 menit) di `ml/models/forecast/` | `services/shelflife` (proyeksi suhu pada status umur simpan) dan `services/alerting` lewat `ForecastModel` |
| 03 Kalibrasi detektor anomali | `03_calibrate_anomaly_hasil.ipynb` | ambang residual + CUSUM pada Dataset B memakai residual `lgbm-forecast-v1`; hasil `services/alerting/anomaly_config.json` | `services/alerting` (peringatan anomali suhu) |

Output ketiganya berisi teks cetakan dari log serta laporan (`dataset_a_eda.md`, `dataset_a_forecast.md`, `anomaly_calibration.md`) dan gambar yang dihasilkan run itu.

## Catatan dan batas

- Untuk notebook 04, 12, 18, dan 25, output hanya teks yang dicetak ke log. Tabel dan grafik yang hanya ditampilkan tidak ada di log. EDA lengkap Dataset C dan D (tabel dan grafik) ada di laporan yang sudah masuk repositori: [`ml/reports/dataset_c_eda.md`](../../reports/dataset_c_eda.md) dan [`ml/reports/dataset_d_eda.md`](../../reports/dataset_d_eda.md).
- Potongan mata Dataset D dibuat oleh `05_prepare_dafif` (dibagi empat kernel paralel) dan `06_merge_dafif`; keduanya tidak disalin karena log-nya hanya kemajuan proses.
- Notebook lain (07 sampai 11, 13 sampai 17, 19 sampai 24, 27, 28) adalah eksperimen sebelumnya atau pembanding dan tidak membentuk produk final.
- Model visi komputer **belum diaktifkan di layanan**; layanan masih membaca `ml/models/cv/metadata.json` (cv-eye-v1).
