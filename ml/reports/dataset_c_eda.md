# EDA Dataset C: kesegaran mata ikan (#72)

Sumber: doi:10.17632/xzyx7pbr3w.1, lisensi CC BY 4.0.

Reproduksi: notebook `ml/notebooks/04_prepare_fish_eyes.ipynb`.

- Berkas pada Mendeley: **4390**; terbaca dan lolos checksum: **4390**.
- Spesies: **8**; kelas: **3**.
- Ukuran asli (sisi terpanjang): median 330 px, terkecil 150 px, terbesar 4160 px.

## Jumlah per spesies dan kelas

| species | sangat_segar | segar | tidak_segar | total |
|---|---|---|---|---|
| Chanos chanos | 168 | 162 | 170 | 500 |
| Eleutheronema tetradactylum | 80 | 80 | 80 | 240 |
| Johnius trachycephalus | 80 | 80 | 80 | 240 |
| Nibea albiflora | 173 | 125 | 121 | 419 |
| Oreochromis mossambicus | 289 | 174 | 162 | 625 |
| Oreochromis niloticus | 328 | 231 | 246 | 805 |
| Rastrelliger faughni | 336 | 216 | 217 | 769 |
| Upeneus moluccensis | 310 | 252 | 230 | 792 |
| Total | 1764 | 1320 | 1306 | 4390 |

## Jumlah per periode pemotretan dan kelas

| period | sangat_segar | segar | tidak_segar | total |
|---|---|---|---|---|
| 1 | 155 | 160 | 160 | 475 |
| 2 | 310 | 320 | 324 | 954 |
| 3 | 1299 | 840 | 822 | 2961 |
| Total | 1764 | 1320 | 1306 | 4390 |

## Split

Uji: periode 1 (30 Sep-5 Okt 2019). Validasi: *Rastrelliger faughni* dan *Upeneus moluccensis* periode 2 (14-19 Okt). Latih: sisanya. Satu periode pemotretan tidak dibagi untuk spesies yang sama, sehingga validasi dan uji berasal dari sesi yang tidak dilihat saat melatih.

| split | sangat_segar | segar | tidak_segar | total |
|---|---|---|---|---|
| test | 155 | 160 | 160 | 475 |
| train | 1459 | 1000 | 982 | 3441 |
| validation | 150 | 160 | 164 | 474 |
| Total | 1764 | 1320 | 1306 | 4390 |

## Spesies per split

| split | spesies |
|---|---|
| test | Chanos chanos, Oreochromis niloticus |
| train | Chanos chanos, Eleutheronema tetradactylum, Johnius trachycephalus, Nibea albiflora, Oreochromis mossambicus, Oreochromis niloticus, Rastrelliger faughni, Upeneus moluccensis |
| validation | Rastrelliger faughni, Upeneus moluccensis |

## Duplikat

| Pemeriksaan | Jumlah |
|---|---|
| Berkas identik (SHA-256 sama) | 0 |
| Pasangan nyaris sama (dHash, jarak ≤ 4) | 65 |
| ... di antaranya lintas split | 2 |
| ... lintas split dengan tanggal pemotretan sama | 0 |
| ... di antaranya lintas kelas | 33 |

![Contoh per spesies dan kelas](figures/dataset_c_samples.jpg)

## Limitasi

- Label berasal dari hari penyimpanan (1-2, 3-4, 5-6). Halaman dataset tidak menyebut uji organoleptik, sehingga model tidak boleh diklaim setara SNI 2729.
- Lokasi asal ikan tidak dicantumkan.
- Setiap kelas dipotret pada tanggal berbeda, sehingga pencahayaan dapat berkorelasi dengan kelas.
- Ikan yang sama tampaknya difoto berulang; identitas ikan tidak tersedia.
- Validasi dan uji masing-masing hanya mencakup dua spesies.
