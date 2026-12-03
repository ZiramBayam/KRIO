# Studi lintas dataset: dasar pemilihan model final

Hasil menguji **1.126 model** pada semua dataset yang tidak ikut melatih masing-masing. Inilah yang dipakai untuk memilih `cv-eye-v4` (DINOv2 `dinov2-mata` + `logistik-kuat`, data latih `C`). Dibuat oleh `ml/scripts/run_evaluate_all_sets.py` (kernel Kaggle `fitall-a` sampai `fitall-d`), `run_stored_sets.py`, `run_external_sets.py`, dan disusun `ml/scripts/build_cross_table.py`.

| Berkas | Isi |
|---|---|
| `cross_table.csv` | satu baris per model: macro-F1 di C periode 1, C periode 2-3, D, MFED, dan dataset baru; **"-" berarti dataset itu dipakai melatih model**; jumlah ujian, rata-rata, nilai terendah, `satu_kelas`, `diurutkan` |
| `cross_ranking.csv` | hanya model yang layak diurutkan (minimal 2 ujian dan tidak menebak satu kelas pada satu ujian pun), urut menurut nilai terendah lalu rata-rata |
| `cross_long.csv` | detail per model dan ujian: foto, akurasi, macro-F1, akurasi seimbang, AUC, recall, dan porsi tebakan "tidak segar" |

Cara membaca dan batasannya:

- Tiap model diuji hanya pada dataset yang bukan data latihnya, sehingga **kolom ujian tiap data latih berbeda**. Karena itu rata-rata antar data latih berbeda tidak sebanding langsung; bandingkan hanya pada ujian yang sama.
- `satu_kelas` berarti pada minimal satu ujian model menebak "tidak segar" untuk kurang dari 15% atau lebih dari 85% foto.
- Model dipilih dari sekitar 1.100 kandidat memakai ujian yang sama, jadi skor model teratas sedikit optimistis.
- Label berasal dari lama simpan (C, MFED), skor organoleptik per spesies-hari (D), dan nama folder (dataset baru, belum terverifikasi).
- Ciri di studi ini dihitung dengan presisi setengah di GPU; notebook final `29_model_final_v4` memakai presisi penuh. Skornya sama sampai tiga desimal pada keempat dataset.
