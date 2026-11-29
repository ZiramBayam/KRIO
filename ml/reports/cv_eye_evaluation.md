# Klasifikasi kesegaran dari mata ikan (#73)

Reproduksi: notebook `ml/notebooks/07_train_cv.ipynb` lalu `08_evaluate_cv.ipynb`.

- Model: **`cv-eye-v1`**, mobilenet_v2, seed 43.
- Status: **tidak dipakai: kalah dari baseline** (aturan PRD §12.5: macro-F1 uji C harus mengalahkan kedua baseline).
- Temperature 4.077; ambang keyakinan rendah 0.70 (keduanya dari validasi).
- ONNX dibandingkan dengan PyTorch pada 16 gambar: selisih logit terbesar 3.37e-06.

Keluaran model adalah **perkiraan kesegaran berbasis hari penyimpanan**, bukan penilaian setara SNI 2729.

## Uji Dataset C (periode yang tidak dilihat)

| Model | Foto | Macro-F1 | Akurasi | F1 sangat_segar | F1 segar | F1 tidak_segar |
|---|---|---|---|---|---|---|
| `cv-eye-v1` | 475 | 0.276 | 0.371 | 0.507 | 0.000 | 0.322 |
| `baseline-mayoritas` | 475 | 0.164 | 0.326 | 0.492 | 0.000 | 0.000 |
| `baseline-hsv` | 475 | 0.337 | 0.392 | 0.537 | 0.287 | 0.186 |

Macro-F1 mobilenet_v2 di 3 seed: 0.256 ± 0.026.

## Ujian luar Dataset D, semua hari

| Model | Foto | Macro-F1 | Akurasi | F1 sangat_segar | F1 segar | F1 tidak_segar |
|---|---|---|---|---|---|---|
| `cv-eye-v1` | 2503 | 0.238 | 0.320 | 0.304 | 0.009 | 0.401 |
| `baseline-mayoritas` | 2503 | 0.092 | 0.159 | 0.275 | 0.000 | 0.000 |
| `baseline-hsv` | 2503 | 0.345 | 0.350 | 0.384 | 0.315 | 0.336 |

Macro-F1 mobilenet_v2 di 3 seed: 0.223 ± 0.015.

## Ujian luar Dataset D, hari 1-6

| Model | Foto | Macro-F1 | Akurasi | F1 sangat_segar | F1 segar | F1 tidak_segar |
|---|---|---|---|---|---|---|
| `cv-eye-v1` | 1333 | 0.261 | 0.346 | 0.476 | 0.009 | 0.298 |
| `baseline-mayoritas` | 1333 | 0.154 | 0.299 | 0.461 | 0.000 | 0.000 |
| `baseline-hsv` | 1333 | 0.439 | 0.470 | 0.598 | 0.416 | 0.304 |

Macro-F1 mobilenet_v2 di 3 seed: 0.263 ± 0.004.

## Validasi Dataset C

| Model | Foto | Macro-F1 | Akurasi | F1 sangat_segar | F1 segar | F1 tidak_segar |
|---|---|---|---|---|---|---|
| `cv-eye-v1` | 474 | 0.254 | 0.363 | 0.510 | 0.098 | 0.155 |
| `baseline-mayoritas` | 474 | 0.160 | 0.316 | 0.481 | 0.000 | 0.000 |
| `baseline-hsv` | 474 | 0.279 | 0.350 | 0.476 | 0.296 | 0.065 |

Macro-F1 mobilenet_v2 di 3 seed: 0.234 ± 0.029.

![Confusion matrix](figures/cv_eye_confusion.png)

## Per spesies, uji C

| Spesies | Foto | Macro-F1 | Akurasi | Diprediksi sangat_segar | Diprediksi segar | Diprediksi tidak_segar |
|---|---|---|---|---|---|---|
| Chanos chanos | 234 | 0.311 | 0.389 | 59% | 0% | 41% |
| Oreochromis niloticus | 241 | 0.202 | 0.353 | 98% | 0% | 2% |

## Per spesies, ujian luar D

| Spesies | Foto | Macro-F1 | Akurasi | Diprediksi sangat_segar | Diprediksi segar | Diprediksi tidak_segar |
|---|---|---|---|---|---|---|
| mackerel | 838 | 0.258 | 0.356 | 68% | 0% | 32% |
| tilapia | 831 | 0.312 | 0.428 | 63% | 0% | 37% |
| tuna | 834 | 0.112 | 0.177 | 96% | 0% | 4% |

## Per hari penyimpanan, ujian luar D

| Hari | Foto | Akurasi | Diprediksi sangat_segar | Diprediksi segar | Diprediksi tidak_segar |
|---|---|---|---|---|---|
| 1 | 160 | 0.944 | 94% | 0% | 6% |
| 2 | 239 | 0.824 | 82% | 0% | 17% |
| 3 | 218 | 0.000 | 78% | 0% | 22% |
| 4 | 238 | 0.008 | 75% | 1% | 24% |
| 5 | 240 | 0.263 | 74% | 0% | 26% |
| 6 | 238 | 0.202 | 80% | 0% | 20% |
| 7 | 239 | 0.402 | 60% | 0% | 40% |
| 8 | 240 | 0.408 | 59% | 0% | 41% |
| 9 | 219 | 0.333 | 67% | 0% | 33% |
| 10 | 233 | 0.223 | 78% | 0% | 22% |
| 11 | 239 | 0.092 | 91% | 0% | 9% |

## Skor keyakinan

| Data | ECE sebelum | ECE sesudah | Porsi ≥ ambang | Akurasi pada porsi itu |
|---|---|---|---|---|
| Uji Dataset C (periode yang tidak dilihat) | 0.222 | 0.027 | 0.0% | - |
| Ujian luar Dataset D, semua hari | 0.261 | 0.095 | 0.0% | - |

## Pemilihan

Arsitektur dipilih dari rata-rata macro-F1 validasi (selisih ≤ 0,005: yang lebih ringan), lalu seed terbaik. Bobot tiap run diambil saat loss validasi terendah.

| Arsitektur | Seed | Tahap | Epoch | Loss validasi | Macro-F1 validasi |
|---|---|---|---|---|---|
| efficientnet_b0 | 42 | 2 | 1 | 1.5515 | 0.200 |
| efficientnet_b0 | 43 | 2 | 1 | 1.5330 | 0.192 |
| efficientnet_b0 | 44 | 2 | 1 | 1.6203 | 0.204 |
| mobilenet_v2 | 42 | 1 | 1 | 1.3148 | 0.200 |
| mobilenet_v2 | 43 | 1 | 1 | 1.2556 | 0.254 |
| mobilenet_v2 | 44 | 1 | 1 | 1.2537 | 0.247 |

## Mengapa hasilnya buruk

**Model ini tidak layak dipakai.** Pada sesi pemotretan yang tidak dilihat saat melatih, hasilnya setara menebak, dan pada uji C kalah dari baseline warna sederhana.

### 1. Pipeline bukan penyebab utamanya

Kontrol: data latih diacak per gambar, 15% ditahan, dengan kode yang sama.

| Dinilai pada | Macro-F1 | Akurasi |
|---|---|---|
| Foto dari sesi yang sama dengan data latih | 0.710 | 0.724 |
| Validasi (sesi lain), model yang sama | 0.229 | 0.350 |

### 2. Kelas berimpit dengan tanggal pemotretan

Di setiap periode, tiap kelas dipotret pada tanggalnya sendiri:

| Periode | sangat_segar | segar | tidak_segar |
|---|---|---|---|
| 1 | 09-30, 10-01 | 10-02, 10-03 | 10-04, 10-05 |
| 2 | 10-14, 10-15 | 10-16, 10-17 | 10-18, 10-19 |
| 3 | 11-10, 11-11 | 11-12, 11-13 | 11-14, 11-15 |

Pencahayaan, latar, dan setelan kamera hari itu berubah bersama label. Model dapat menurunkan loss dengan mengenali kondisi hari pemotretan, yang tidak berlaku pada periode lain. Ini penjelasan yang paling sesuai dengan bukti nomor 1 dan 3, tetapi belum diuji secara langsung.

### 3. Variasi augmentasi dan normalisasi warna tidak mengatasinya

MobileNetV2, seed 42, dinilai pada validasi saja (`ml/scripts/run_cv_variants.py`):

| Variasi | Macro-F1 pada loss terendah | Macro-F1 tertinggi di epoch mana pun |
|---|---|---|
| acuan | 0.200 | 0.273 |
| jitter-warna | 0.243 | 0.270 |
| augmentasi-kuat | 0.268 | 0.268 |
| gray-world | 0.180 | 0.239 |
| gray-world+kontras+jitter | 0.178 | 0.196 |
| abu-abu | 0.230 | 0.325 |
| hanya-kepala | 0.200 | 0.266 |

### 4. Kelemahan resep pelatihan

Bobot diambil saat loss validasi terendah. Karena loss validasi naik sejak awal, bobot itu berasal dari epoch pertama, sehingga model akhir hampir belum disesuaikan (macro-F1 pada data latih hanya 0.52-0.63). Ini memperburuk angka, tetapi macro-F1 tertinggi di epoch mana pun pada tabel di atas tetap rendah.

### 5. Data efektifnya kecil

Hanya tiga periode pemotretan, dan ikan yang sama tampaknya difoto berulang. Jumlah gambar jauh lebih besar daripada jumlah contoh yang benar-benar berbeda.

### Pembanding dari literatur

| Studi pada Dataset C | Kelas | Pembagian data | Akurasi dilaporkan |
|---|---|---|---|
| [Prasetyo dkk., 2022 (MB-BE)](https://doi.org/10.1016/j.inpa.2022.01.002) | 24 | 60/20/20, sesi tidak disebut dipisah | 60,02% uji (63,21% validasi) |
| [Prasetyo dkk., 2022 (ResNet50, makalah yang sama)](https://doi.org/10.1016/j.inpa.2022.01.002) | 24 | 60/20/20, sesi tidak disebut dipisah | 78,82% uji |
| [Zare Kordkheili dkk., 2026 (Inception-v3 + SVM)](https://doi.org/10.22092/ijfs.2026.135404) | 24 | 60/20/20, sesi tidak disebut dipisah | 81,21% |
| [Hoang dkk., 2025 (fitur buatan tangan + LightGBM)](https://arxiv.org/abs/2510.17145) | 3 | acak 80/20 | 77,56% |
| [Hoang dkk., 2025 (Swin-Tiny + ensemble)](https://arxiv.org/abs/2510.24814) | 3 | 64/16/20, sesi tidak disebut dipisah | 85,99% |

Angka 24 kelas (8 spesies x 3 tingkat kesegaran) tidak sebanding dengan angka 3 kelas. Tidak ada studi yang menyebut memisahkan sesi pemotretan, sehingga angka 3 kelasnya lebih sebanding dengan kontrol nomor 1 daripada dengan uji lintas sesi di laporan ini.

## Limitasi

- Label Dataset C berasal dari hari penyimpanan; uji organoleptik tidak disebutkan.
- Validasi dan uji C masing-masing hanya dua spesies; asal ikan tidak diketahui.
- Label Dataset D perkiraan dari hari penyimpanan; uji organoleptik di sana dilakukan pada ikan lain.
- D berasal dari 30 ikan yang difoto berulang. Potongan mata dibuat otomatis; 10 potongan ditolak saat pemeriksaan.
- Hanya foto mata; belum ada data insang, daging, atau foto ponsel pengguna KRIO.
