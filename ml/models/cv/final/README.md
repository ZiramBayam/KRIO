# Model final: cv-eye-v3

**Ini model kesegaran ikan yang dipilih untuk proyek. Ia menggantikan `cv-eye-v2`.** Statusnya: final, **belum diaktifkan di layanan**. Layanan masih membaca `ml/models/cv/metadata.json` (cv-eye-v1) dan tidak terpengaruh oleh folder ini.

| Hal | Isi |
|---|---|
| Arsitektur | ConvNeXt-Base pretrained (dibekukan) + regresi logistik |
| Masukan | foto close-up satu mata; hanya lingkaran radius 0,36 di tengah yang dibaca |
| Keluaran | peluang `tidak_segar`; 0,5 ke atas berarti tidak segar |
| Dilatih pada | MFED (4.052) dan mata Dataset D (2.503). **Dataset C tidak dipakai melatih.** |
| Yang dilatih | 1.025 angka regresi logistik; ConvNeXt tidak dilatih ulang |
| Notebook pelatihan | [`ml/notebooks/21_model_final_v3.ipynb`](../../../notebooks/21_model_final_v3.ipynb) |

## Mengapa data latihnya diganti

Pada percobaan yang membandingkan susunan data latih dengan foto ujian yang sama (gelombang 2 dan 3 Dataset C, hari ganjil dan genap Dataset D, separuh MFED), menambahkan Dataset C menurunkan skor. Rata-rata macro-F1: MFED + D 0,727; C + MFED + D (susunan cv-eye-v2) 0,684.

## Hasil uji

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

## Batasan

- Hanya **12% foto tidak segar yang tertangkap** pada ujian utama (43% pada ketiga gelombang digabung).
- Pada gelombang 1 akurasi dan akurasi seimbang tidak melampaui menebak mayoritas; macro-F1 di atasnya.
- Rata-rata 10 foto menaikkan macro-F1 pada gelombang 2 (0,687) dan 3 (0,650), tetapi tidak pada gelombang 1 (0,400).
- Skor pada uji di dalam Dataset D (hari atau jenis ikan baru) jauh lebih tinggi, sekitar 0,8, tetapi itu dari pemotretan yang sama dengan data latihnya. Dataset D dan MFED seluruhnya dipakai melatih, sehingga tidak bisa menguji model ini.
- Label berasal dari lama simpan; label Dataset D memakai uji organoleptik pada ikan lain.
- Belum diuji pada foto pengguna. Model ini tidak boleh dipakai menentukan keamanan pangan.

## Memakai model

Berkas `cv-eye-v3.onnx` (350.529.277 byte) melebihi batas ukuran GitHub, jadi tidak ada di repositori. Berkas itu dihasilkan notebook di atas (keluaran run Kaggle). SHA-256 tercatat di `cv-eye-v3.json`. `cv-eye-v3-head.json` berisi rata-rata, sebaran, dan bobot regresi logistik.

```bash
pip install -r ml/requirements.txt Pillow
python3 -m ml.scripts.predict_eye --model /lokasi/cv-eye-v3.onnx foto.jpg folder_foto/
```

## Uji pada dataset baru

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

## Versi sebelumnya: cv-eye-v2

`cv-eye-v2` (notebook `20_model_final.ipynb`, berkas `cv-eye-v2*.json` di folder ini) memakai resep yang sama tetapi dilatih juga dengan Dataset C gelombang 2-3. Hasil ujian utamanya tercatat di `cv-eye-v2.json`: akurasi 66,5%, macro-F1 0,540, akurasi seimbang 0,554, 21% foto tidak segar tertangkap. Berkas ONNX-nya tidak ada di repositori.

## Sumber

Dataset C (doi:10.17632/xzyx7pbr3w.1, hanya untuk uji), Dataset D (doi:10.17632/vx4ptwk3pb.1), dan MFED (doi:10.17632/67nmx3mhwh.2), ketiganya CC BY 4.0. Bobot ConvNeXt-Base dari `timm/convnext_base.fb_in22k_ft_in1k` (Apache-2.0).
