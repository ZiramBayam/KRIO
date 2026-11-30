# EDA Dataset D: DaFiF, potongan mata (#72)

Sumber: doi:10.17632/vx4ptwk3pb.1, lisensi CC BY 4.0. Dipakai hanya sebagai ujian luar.

Reproduksi: notebook `ml/notebooks/05_prepare_dafif.ipynb` (empat bagian paralel) lalu `06_merge_dafif.ipynb`.

- Foto: **2536**; diproses: **2536**; mata terdeteksi: **2536** (100.0%).
- Detektor: `google/owlv2-base-patch16-ensemble`, skor minimum 0.05, sisi potongan 1.6x kotak mata.
- Sisi potongan pada foto asli: median 264 px.

Contoh potongan (baris: kembung, tilapia, tuna; kolom: hari 1-11):

![Contoh potongan mata](figures/dataset_d_samples.jpg)

## Label perkiraan (hari penyimpanan, mengikuti Dataset C)

| species | sangat_segar | segar | tidak_segar | total |
|---|---|---|---|---|
| mackerel | 140 | 160 | 559 | 859 |
| tilapia | 120 | 160 | 560 | 840 |
| tuna | 140 | 140 | 557 | 837 |
| Total | 400 | 460 | 1676 | 2536 |

## Deteksi per spesies

| spesies | foto | terdeteksi | persen | median skor |
|---|---|---|---|---|
| mackerel | 859 | 859 | 100.0% | 0.563 |
| tilapia | 840 | 840 | 100.0% | 0.564 |
| tuna | 837 | 837 | 100.0% | 0.627 |

## Deteksi per hari

| hari | foto | terdeteksi | persen |
|---|---|---|---|
| 1 | 160 | 160 | 100.0% |
| 2 | 240 | 240 | 100.0% |
| 3 | 220 | 220 | 100.0% |
| 4 | 240 | 240 | 100.0% |
| 5 | 240 | 240 | 100.0% |
| 6 | 240 | 240 | 100.0% |
| 7 | 240 | 240 | 100.0% |
| 8 | 240 | 240 | 100.0% |
| 9 | 240 | 240 | 100.0% |
| 10 | 236 | 236 | 100.0% |
| 11 | 240 | 240 | 100.0% |

## Foto identik

**23** foto muncul lebih dari sekali (46 baris); 20 di antaranya tercatat pada hari berbeda dan 0 berlabel berbeda. Evaluasi memakai satu salinan.

| Spesies | Hari | Sesi | Baris |
|---|---|---|---|
| mackerel | 8 | 2 | 20 |
| mackerel | 9 | 1 | 20 |
| tuna | 7 | 1 | 2 |
| tuna | 10 | 2 | 4 |

## Pemeriksaan potongan

Seluruh potongan diperiksa lewat lembar contoh: **10** ditolak karena bukan mata, **2526** dipakai (99.6%). Mata yang rusak, keruh, atau cekung tetap dipakai. Pemeriksaan dilakukan pada ukuran kecil, sehingga kesalahan halus dapat terlewat.

| Foto | Spesies | Hari | Alasan |
|---|---|---|---|
| Day 4/Session 1/Mackerel/IMG_20240122_101409.jpg | mackerel | 4 | lingkaran pada baki |
| Day 2/Session 1/Tilapia/IMG20240120110852.jpg | tilapia | 2 | bercak pada badan |
| Day 3/Session 1/Tilapia/IMG20240121102950.jpg | tilapia | 3 | bercak pada badan |
| Day 3/Session 2/Tilapia/IMG20240121115017.jpg | tilapia | 3 | bercak pada badan |
| Day 4/Session 2/Tilapia/IMG_20240122_154543.jpg | tilapia | 4 | bercak pada badan |
| Day 6/Session 1/Tilapia/IMG20240124104151.jpg | tilapia | 6 | lingkaran pada baki |
| Day 6/Session 2/Tilapia/IMG20240124115539.jpg | tilapia | 6 | bercak pada badan |
| Day 9/Session 1/Tilapia/IMG20240127092834.jpg | tilapia | 9 | bercak pada badan |
| Day 10/Session 2/Tilapia/IMG_20240128_135927.jpg | tilapia | 10 | bercak pada badan |
| Day 11/Session 2/Tilapia/IMG20240129140928.jpg | tilapia | 11 | mulut ikan |

## Limitasi

- Label hanya perkiraan dari hari penyimpanan; uji organoleptik pada dataset ini dilakukan terhadap ikan lain.
- 30 ikan (10 per spesies) difoto berulang.
- Warna baki berubah menurut hari dan sebagian masih terlihat di potongan.
- Nama spesies mengikuti folder dataset (Mackerel, Tilapia, Tuna).
