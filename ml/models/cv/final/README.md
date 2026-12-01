# Model final: cv-eye-v2

**Ini model kesegaran ikan yang dipilih untuk proyek.** Statusnya: final, **belum diaktifkan di layanan**. Layanan masih membaca `ml/models/cv/metadata.json` (cv-eye-v1) dan tidak terpengaruh oleh folder ini.

| Hal | Isi |
|---|---|
| Arsitektur | ConvNeXt-Base pretrained (dibekukan) + regresi logistik |
| Masukan | foto close-up satu mata; hanya lingkaran radius 0,36 di tengah yang dibaca |
| Keluaran | peluang `tidak_segar`; 0,5 ke atas berarti tidak segar |
| Dilatih pada | Dataset C periode 2-3 (3.915), MFED (4.052), mata Dataset D (2.503) |
| Yang dilatih | 1.025 angka regresi logistik; ConvNeXt tidak dilatih ulang |
| Notebook pelatihan | [`ml/notebooks/20_model_final.ipynb`](../../../notebooks/20_model_final.ipynb) |

## Hasil uji akhir

Dataset C periode 1 (475 foto: 315 segar, 160 tidak segar), dijalankan satu kali dengan pengaturan yang ditetapkan sebelumnya.

| Model | Akurasi | Macro-F1 | Akurasi seimbang | AUC |
|---|---|---|---|---|
| **cv-eye-v2** | 66,5% | 0,540 | 0,554 | 0,670 |
| Warna HSV + regresi logistik | 64,8% | 0,574 | 0,573 | 0,608 |
| Tebak mayoritas | 66,3% | 0,399 | 0,500 | - |
| cv-eye-v2, rata-rata 10 foto | 67,0% | 0,411 | 0,505 | - |

| Kenyataan | Ditebak segar | Ditebak tidak segar |
|---|---|---|
| Segar (315) | 282 | 33 |
| Tidak segar (160) | 126 | 34 |

## Batasan

- **Hanya 21% foto tidak segar yang tertangkap** pada uji akhir.
- Macro-F1 **di bawah baseline warna** dan akurasinya setara menebak mayoritas. Model ini tidak boleh dipakai menentukan keamanan pangan.
- Rata-rata peluang naik mengikuti kesegaran (sangat segar 0,14; segar 0,28; tidak segar 0,31), tetapi sebagian besar tetap di bawah ambang. Ambang tidak diubah setelah melihat hasil.
- Pada uji di dalam Dataset D (hari atau spesies yang tidak dilatih) konfigurasi yang sama mencapai akurasi 77-84% dan macro-F1 0,74-0,81, dengan kamera dan tempat yang sama dengan data latihnya.
- Periode 1 pernah dilihat model awal `cv-eye-v1` dan ikut pembagian acak pada replikasi Swin-Tiny; pengaturan model ini tidak dipilih memakainya.
- Label berasal dari lama simpan; label Dataset D memakai uji organoleptik pada ikan lain.
- Belum diuji pada foto pengguna.

## Memakai model

Berkas `cv-eye-v2.onnx` (350.529.277 byte) melebihi batas ukuran GitHub, jadi tidak ada di repositori. Berkas itu dihasilkan notebook di atas (keluaran run Kaggle). SHA-256 tercatat di `cv-eye-v2.json`. `cv-eye-v2-head.json` berisi rata-rata, sebaran, dan bobot regresi logistik.

```bash
pip install -r ml/requirements.txt Pillow
python3 -m ml.scripts.predict_eye --model /lokasi/cv-eye-v2.onnx foto.jpg folder_foto/
```

Pra-proses berpengaruh: pada foto asli yang diperkecil dengan cara berbeda dari saat pelatihan, 463 dari 475 tebakan sama (akurasi 64,8%, macro-F1 0,508). Di laptop pengembang, satu foto diproses sekitar 0,1 detik di CPU.

## Sumber

Dataset C (doi:10.17632/xzyx7pbr3w.1), Dataset D (doi:10.17632/vx4ptwk3pb.1), dan MFED (doi:10.17632/67nmx3mhwh.2), ketiganya CC BY 4.0. Bobot ConvNeXt-Base dari `timm/convnext_base.fb_in22k_ft_in1k` (Apache-2.0).
