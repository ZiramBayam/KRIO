# Model final: cv-eye-v4

**Ini model kesegaran ikan yang dipilih untuk proyek. Ia menggantikan `cv-eye-v3`.** Statusnya: final dan **aktif di layanan** sebagai indikasi dengan batasan (lihat bagian Batasan), bukan penentu keamanan pangan. Layanan memuat berkas ONNX dari `KRIO_FRESHNESS_MODEL` (bawaan `$KRIO_DATA_DIR/models/cv-eye-v4.onnx`) dan hanya memakainya jika SHA-256 berkas sama dengan [metadata model aktif](../metadata.json). Jika berkas tidak ada atau tidak cocok, foto tetap disimpan tanpa klasifikasi.

| Hal | Isi |
|---|---|
| Arsitektur | DINOv2 ViT-B/14 pretrained (`vit_base_patch14_dinov2.lvd142m`, dibekukan) + regresi logistik |
| Masukan | foto close-up satu mata; hanya lingkaran radius 0,42 di tengah yang dibaca |
| Keluaran | peluang `tidak_segar`; 0,5 ke atas berarti tidak segar (di bawah 0,7 keyakinan ditandai "kurang yakin") |
| Dilatih pada | mata Dataset C periode 2 dan 3 (3.915 foto; 1.146 tidak segar). **Periode 1, Dataset D, dan MFED tidak dipakai melatih.** |
| Yang dilatih | 769 angka regresi logistik (C = 0,001, bobot kelas seimbang); DINOv2 tidak dilatih ulang |
| Notebook pelatihan | [`ml/notebooks/29_model_final_v4.ipynb`](../../../notebooks/29_model_final_v4.ipynb) |

## Mengapa model ini

Dari sekitar 1.100 model yang pernah dilatih (7 susunan data latih x 30 jenis ciri x 5 pengklasifikasi, Swin-Tiny, ConvNeXt latih ulang, MB-BE, dan model pihak lain), tiap model diuji pada semua dataset yang tidak ikut melatihnya. Model ini dipilih karena:

- **Dilatih dengan Dataset C**, yang difoto dengan ponsel pada latar dan cahaya bervariasi (Prasetyo dkk. 2022, bagian 2.1; sudah dicek ke teks makalahnya), jenis masukan yang paling dekat dengan foto pengguna website.
- **Skornya paling tinggi pada tiga dataset yang tidak melatihnya** (C gelombang 1, D, MFED).
- **Kepala klasifikasi sederhana** (769 angka) pada ciri beku, sehingga kecil kemungkinan menghafal.

Pembandingnya model yang sama yang dilatih di Dataset D saja: pada dua ujian yang sama (C gelombang 1 dan MFED) selisihnya hanya sekitar 0,013 macro-F1, yang belum bisa dibedakan dari kebetulan. Model D lebih stabil pada sumber foto asing (dataset baru: 0,572 dibanding 0,442). Keputusan ini berkeyakinan sedang.

## Hasil uji

Tidak ada foto di tabel ini yang dipakai melatih. Ambang 0,5 ditetapkan sebelum uji. Peluang berasal dari berkas ONNX.

| Ujian | Foto (segar / tidak) | Akurasi | **Macro-F1** | Akurasi seimbang | AUC | Segar tertangkap | Tidak segar tertangkap | Mayoritas data latih (akurasi / macro-F1) |
|---|---|---|---|---|---|---|---|---|
| C gelombang 1 | 475 (315 / 160) | 66,9% | **0,610** | 0,606 | 0,706 | 80% | 41% | 66,3% / 0,399 |
| D (mata) | 2.503 (776 / 1.727) | 74,6% | **0,682** | 0,672 | 0,775 | 48% | 87% | 31,0% / 0,237 |
| MFED | 4.052 (2.579 / 1.473) | 60,3% | **0,581** | 0,583 | 0,616 | 66% | 51% | 63,6% / 0,389 |
| Dataset mata baru (tambahan) | 814 (431 / 383) | 50,1% | **0,442** | 0,522 | 0,519 | 17% | 88% | 52,9% / 0,346 |

Matriks kebingungan, histogram peluang, dan foto uji lengkap dengan label benar dan tebakan model ada di:

- ringkasan: [`cv-eye-v4-ringkasan.png`](cv-eye-v4-ringkasan.png)
- contoh foto (bingkai hijau = benar, merah = salah; lingkaran putus-putus = area yang dibaca model): folder [`cv-eye-v4-contoh/`](cv-eye-v4-contoh/), yaitu `C_gelombang_1`, `D`, `MFED`, dan `dataset_baru`, masing-masing `_acak` (48 foto acak) dan `_salah` (48 foto yang ditebak salah)
- tebakan setiap foto (7.844 baris): [`cv-eye-v4-predictions.csv`](cv-eye-v4-predictions.csv)
- salinan notebook dengan output tiap sel: [`29_model_final_v4_hasil.ipynb`](../../../notebooks/hasil/29_model_final_v4_hasil.ipynb). Output disusun ulang dari log, kartu, prediksi, dan gambar run Kaggle yang asli (penjelasannya di sel pertama), karena berkas yang sudah dijalankan tidak bisa diunduh lewat CLI
- log eksekusi asli notebook di Kaggle (jumlah foto, selisih ONNX, waktu, SHA-256): [`cv-eye-v4-log-pelatihan.txt`](cv-eye-v4-log-pelatihan.txt)
- galeri lengkap semua foto tiga dataset utama (zip, tidak ada di git karena besar) adalah keluaran notebook di Kaggle.

## Kepatuhan aturan PRD §12.5

| Uji | Foto | cv-eye-v4 macro-F1 / akurasi | Mayoritas macro-F1 / akurasi | HSV macro-F1 / akurasi | Hasil |
|---|---:|---:|---:|---:|---|
| Dataset C gelombang 1, uji utama | 475 | **0,610 / 66,9%** | 0,399 / 66,3% | 0,542 / 63,2% | **LOLOS** |
| Dataset D, potongan mata | 2.503 | **0,682 / 74,6%** | 0,237 / 31,0% | 0,491 / 49,1% | **LOLOS** |

Ketiga metode dinilai pada berkas dan label biner yang sama dari
[`cv-eye-v4-predictions.csv`](cv-eye-v4-predictions.csv). Pembanding mayoritas
memakai kelas terbanyak dari 3.915 foto latih Dataset C periode 2–3, yaitu
`segar`. Pembanding HSV memakai histogram warna dan regresi logistik dari
[`baselines.py`](../../../cv/baselines.py). Kekuatan regularisasi 10 dipilih
berdasarkan macro-F1 pada 474 foto validasi C. Setelah pemilihan, HSV dilatih
ulang pada seluruh periode 2–3. Foto C diverifikasi terhadap manifes sumber dan
potongan D diambil dari hasil persiapan Dataset D dengan manifes yang sama.
Label D memakai agregat organoleptik per spesies dan hari pada ikan lain yang
disimpan bersama ikan yang difoto. Metrik dihitung dengan
[`metrics.summarize`](../../../cv/metrics.py).

Model melampaui kedua pembanding pada macro-F1, metrik utama PRD. Set C
gelombang 1 dan D dipakai memilih model dari banyak kandidat, sehingga hasil
dapat optimistis. Evaluasi pada foto ponsel pengguna KRIO dan uji mutu per ikan
masih diperlukan.

## Batasan

- **Dipilih memakai ujian yang sama.** Model dipilih dari sekitar 1.100 kandidat dengan ujian yang sama dengan tabel di atas, sehingga skornya sedikit optimistis dan bukan ujian akhir yang bersih. Ujian yang bersih adalah foto pengguna website, yang belum ada.
- **Akurasi hampir tidak melampaui menebak mayoritas.** Pada C gelombang 1 akurasi 66,9% dibanding 66,3%, dan pada MFED 60,3% dibanding 63,6% (di bawah). Macro-F1 di atas pembanding, tetapi selisihnya moderat.
- **Foto tidak segar sering terlewat.** Hanya 41% tertangkap pada C gelombang 1 dan 51% pada MFED. Pada D sebaliknya: 87% tidak segar tertangkap, tetapi hanya 48% foto segar yang ditebak segar (D berisi 69% foto tidak segar).
- **Sensitif terhadap sumber foto.** Porsi foto yang ditebak tidak segar berayun dari 27% (C) sampai 86% (dataset baru). Pada dataset baru model menebak "tidak segar" untuk 86% foto: akurasinya (50,1%) di bawah menebak mayoritas (52,9%), AUC hanya 0,519, dan hanya 17% foto segar yang ditebak segar. Label dataset itu juga belum terverifikasi.
- **Mata di Dataset C dipotong otomatis dari foto satu kotak penuh ikan** (Prasetyo dkk. 2022, Gambar 1), sehingga kecil dan kurang tajam. Foto close-up di website bisa berbeda skala dan ketajamannya; perlu langkah crop mata atau panduan memotret.
- **Satu sumber ponsel bukan semua ponsel.** Model ponsel dan lokasi pemotretan tidak diketahui.
- **Label berasal dari lama simpan** (C, MFED) atau skor organoleptik rata-rata per spesies-hari pada ikan lain (D), bukan penilaian tiap foto.
- Perkiraan jujur pada foto dari sumber baru: macro-F1 sekitar 0,5 sampai 0,6. Model ini tidak boleh dipakai menentukan keamanan pangan.

## Pengembangan ke depan

1. Standarkan pengambilan foto di aplikasi (mata close-up, pas di lingkaran, cahaya merata) dan tambahkan langkah crop mata.
2. Kumpulkan foto nyata dengan label per foto dan uji sensori, lalu nilai ulang model dan kalibrasi ambang per sumber.
3. Tambahkan data dari sumber dan spesies yang lebih beragam. Hasil kita menunjukkan menambah data tidak otomatis membantu, jadi pilih sumbernya.
4. Fine-tuning hanya setelah data cukup banyak dan beragam (dulu terbukti lebih buruk daripada ciri beku).

## Memakai model

Berkas `cv-eye-v4.onnx` (343.149.326 byte) melebihi batas ukuran GitHub, jadi tidak ada di repositori. Berkas itu dihasilkan notebook di atas (keluaran run Kaggle). SHA-256 tercatat di `cv-eye-v4.json`. `cv-eye-v4-head.json` berisi rata-rata, sebaran, dan bobot regresi logistik (768 ciri).

```bash
pip install -r ml/requirements.txt Pillow
python3 -m ml.scripts.predict_eye --model /lokasi/cv-eye-v4.onnx foto.jpg folder_foto/
```

Dari Python:

```python
from ml.cv.final_v4 import FinalFreshnessModel
hasil = FinalFreshnessModel("cv-eye-v4.onnx").classify(PIL.Image.open("mata.jpg"))
```

Satu foto memakan sekitar 0,17 detik di CPU laptop.

---

## Model sebelumnya: cv-eye-v3

**Model ini dulu dipilih sebagai final dan menggantikan `cv-eye-v2`. Sekarang ia digantikan `cv-eye-v4`.** Layanan tidak memakai model ini.

| Hal | Isi |
|---|---|
| Arsitektur | ConvNeXt-Base pretrained (dibekukan) + regresi logistik |
| Masukan | foto close-up satu mata; hanya lingkaran radius 0,36 di tengah yang dibaca |
| Keluaran | peluang `tidak_segar`; 0,5 ke atas berarti tidak segar |
| Dilatih pada | MFED (4.052) dan mata Dataset D (2.503). **Dataset C tidak dipakai melatih.** |
| Yang dilatih | 1.025 angka regresi logistik; ConvNeXt tidak dilatih ulang |
| Notebook pelatihan | [`ml/notebooks/21_model_final_v3.ipynb`](../../../notebooks/21_model_final_v3.ipynb) |

### Mengapa data latihnya diganti

Pada percobaan yang membandingkan susunan data latih dengan foto ujian yang sama (gelombang 2 dan 3 Dataset C, hari ganjil dan genap Dataset D, separuh MFED), menambahkan Dataset C menurunkan skor. Rata-rata macro-F1: MFED + D 0,727; C + MFED + D (susunan cv-eye-v2) 0,684.

### Hasil uji

Dataset C seluruhnya belum pernah dilihat cv-eye-v3. Ambang 0,5, ditetapkan sebelum ujian.

| Ujian | Foto | Akurasi | Macro-F1 | Akurasi seimbang | Tebak mayoritas (akurasi / macro-F1) |
|---|---|---|---|---|---|
| **C gelombang 1 (ujian utama)** | 475 | 62,5% | **0,467** | 0,501 | 66,3% / 0,399 |
| C gelombang 2 (tambahan) | 954 | 71,2% | 0,628 | 0,624 | 66,0% / 0,398 |
| C gelombang 3 (tambahan) | 2.961 | 62,3% | 0,577 | 0,593 | 72,2% / 0,419 |
| Ketiganya digabung | 4.390 | 64,3% | 0,580 | - | 70,3% / - |

Pada ujian utama (gelombang 1), cv-eye-v2 mendapat 66,5% / macro-F1 0,540, **lebih tinggi daripada cv-eye-v3**. Hanya gelombang 1 yang dapat dibandingkan langsung, karena cv-eye-v2 belajar dari gelombang 2 dan 3. Gelombang 1 hanya berisi 2 spesies dan 12 kelompok spesies-tanggal, jadi selisihnya belum tentu menetap. Gelombang 2 dan 3 ikut menjadi dasar memilih MFED + D sehingga kurang bersih. Model warna HSV yang belajar dari data yang sama mendapat macro-F1 0,412, 0,377, dan 0,412 pada ketiga gelombang.

Gelombang 1 sudah dipakai menguji cv-eye-v2, sehingga ini pengujian kedua pada data yang sama. cv-eye-v3 satu-satunya kandidat baru yang diuji di sana dan tidak ada yang diubah setelah hasilnya terlihat.

| Gelombang 1 | Ditebak segar | Ditebak tidak segar |
|---|---|---|
| Segar (315) | 278 | 37 |
| Tidak segar (160) | 141 | 19 |

### Batasan

- Hanya **12% foto tidak segar yang tertangkap** pada ujian utama (43% pada ketiga gelombang digabung).
- Pada gelombang 1 akurasi dan akurasi seimbang tidak melampaui menebak mayoritas; macro-F1 di atasnya.
- Rata-rata 10 foto menaikkan macro-F1 pada gelombang 2 (0,687) dan 3 (0,650), tetapi tidak pada gelombang 1 (0,400).
- Skor pada uji di dalam Dataset D (hari atau jenis ikan baru) jauh lebih tinggi, sekitar 0,8, tetapi itu dari pemotretan yang sama dengan data latihnya. Dataset D dan MFED seluruhnya dipakai melatih, sehingga tidak bisa menguji model ini.
- Label berasal dari lama simpan; label Dataset D memakai uji organoleptik pada ikan lain.
- Belum diuji pada foto pengguna. Model ini tidak boleh dipakai menentukan keamanan pangan.

### Memakai model

Berkas `cv-eye-v3.onnx` (350.529.277 byte) melebihi batas ukuran GitHub, jadi tidak ada di repositori. Berkas itu dihasilkan notebook di atas (keluaran run Kaggle). SHA-256 tercatat di `cv-eye-v3.json`. `cv-eye-v3-head.json` berisi rata-rata, sebaran, dan bobot regresi logistik.

```bash
pip install -r ml/requirements.txt Pillow
python3 -m ml.scripts.predict_eye --model /lokasi/cv-eye-v3.onnx foto.jpg folder_foto/
```

### Uji pada dataset baru

Kedua model diuji pada foto mata yang tidak pernah dilihat keduanya: dataset Kaggle `abdullah525/fish-freshness-new-dataset` (Apache-2.0), folder `eye-fresh` dan `eye-non-fresh`, ikan Indonesia, 640x640. Dari 814 gambar asli (431 segar, 383 tidak segar): 235 foto kelompok `valid` dan `test`, ditambah satu salinan per gambar asli dari kelompok `train` (berkas `train` tiga kali lipat karena augmentasi). Tidak ada foto yang sama dengan Dataset C atau MFED (Dataset D belum diperiksa), dan satu gambar tidak pernah punya dua label.

Label hanya berupa nama folder. Dataset itu tidak menjelaskan cara pelabelannya, jadi label belum terverifikasi dengan uji organoleptik. Model warna HSV yang belajar dari kelompok `train` dataset itu mencapai macro-F1 0,67 pada `valid` dan `test`, jadi labelnya konsisten dan dapat dipelajari, tetapi sebagian foto berlabel tidak segar tampak jernih.

| Model | Akurasi | Macro-F1 | AUC | Tidak segar tertangkap |
|---|---|---|---|---|
| cv-eye-v2 | 43,4% | 0,429 | 0,406 | 57% |
| **cv-eye-v3** | 50,5% | **0,485** | 0,493 | 35% |
| Tebak mayoritas | 52,9% | 0,346 | - | - |

Selisih macro-F1 v3 terhadap v2 adalah +0,055 (selang 95%: 0,022 sampai 0,088; foto dianggap saling bebas). Keduanya **tidak lebih baik daripada menebak**: akurasi di bawah tebak mayoritas, dan AUC v2 di bawah 0,5 (peluangnya terbalik). Pada dataset baru ini v3 sedikit lebih baik daripada v2, tetapi tidak berguna.

Menjalankan perbandingan pada foto berlabel sendiri:

```bash
python3 -m ml.scripts.compare_models --model v2=cv-eye-v2.onnx --model v3=cv-eye-v3.onnx \
    --data folder_foto --fresh segar --spoiled tidak_segar --out hasil.csv
```

### Versi sebelumnya: cv-eye-v2

`cv-eye-v2` (notebook `20_model_final.ipynb`, berkas `cv-eye-v2*.json` di folder ini) memakai resep yang sama tetapi dilatih juga dengan Dataset C gelombang 2-3. Hasil ujian utamanya tercatat di `cv-eye-v2.json`: akurasi 66,5%, macro-F1 0,540, akurasi seimbang 0,554, 21% foto tidak segar tertangkap. Berkas ONNX-nya tidak ada di repositori.

### Sumber

Dataset C (doi:10.17632/xzyx7pbr3w.1, hanya untuk uji), Dataset D (doi:10.17632/vx4ptwk3pb.1), dan MFED (doi:10.17632/67nmx3mhwh.2), ketiganya CC BY 4.0. Bobot ConvNeXt-Base (cv-eye-v2 dan v3) dari `timm/convnext_base.fb_in22k_ft_in1k` dan bobot DINOv2 (cv-eye-v4) dari `timm/vit_base_patch14_dinov2.lvd142m`, keduanya Apache-2.0. Untuk cv-eye-v4 hanya Dataset C yang melatih; D dan MFED adalah ujian.
