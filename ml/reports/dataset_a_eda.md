# EDA Dataset A: rantai dingin stroberi (#107)

Sumber: [A Time-Temperature Dataset for the Strawberry Cold Chain Across Multiple Shipments and Locations](https://data.mendeley.com/datasets/nxttkftnzk), Abdella, Brecht, Uysal. Lisensi CC BY 4.0.

Reproduksi: `python3 -m ml.scripts.run_eda_dataset_a`

## Ringkasan

- Berkas sensor terbaca: **52** dari 52 (pengiriman 1 hanya punya 7 pencatat).
- Baris mentah: **68329**; baris bersih berisi suhu: **82259**.
- Baris berstempel waktu tanpa nilai terbaca: 0.
- Stempel waktu ganda yang dibuang: 3.
- Baris grid kosong karena celah > 25 menit: 18.

## Per pengiriman

| Pengiriman | Sensor | Interval (menit) | Rentang dipakai (hari) | Baris | Porsi rantai dingin | Excursion di rantai dingin | Median rantai dingin (°C) |
|---|---|---|---|---|---|---|---|
| 1 | 7 | 5 | 7.7 | 13689 | 73% | 0.6% | 2.50 |
| 2 | 9 | 10 | 4.0 | 6019 | 93% | 16.3% | 2.11 |
| 3 | 9 | 10 | 9.7 | 18670 | 98% | 7.7% | 2.61 |
| 4 | 9 | 10 | 6.3 | 14098 | 97% | 6.0% | 1.28 |
| 5 | 9 | 10 | 8.1 | 19443 | 98% | 9.2% | 2.28 |
| 6 | 9 | 10 | 5.9 | 10340 | 97% | 11.5% | 2.50 |

![Rekaman per pengiriman](figures/dataset_a_shipments.png)

## Segmen excursion

Excursion: suhu > 4 °C setelah sensor pernah mencapai batas tersebut.

- Segmen: **112**, di antaranya **79** berdurasi minimal 30 menit.
- Median durasi: 62 menit; terpanjang: 77.0 jam.

| Pengiriman | Segmen | Total durasi (jam) | Suhu tertinggi (°C) |
|---|---|---|---|
| 1 | 7 | 4.8 | 8.7 |
| 2 | 24 | 75.8 | 12.1 |
| 3 | 42 | 116.7 | 12.6 |
| 4 | 13 | 67.8 | 12.3 |
| 5 | 14 | 146.8 | 10.1 |
| 6 | 12 | 95.8 | 8.6 |

## Sensor cakupan pendek

Cakupan kurang dari 24 jam. Tetap disimpan, ditandai di metadata.

| Sensor | Baris mentah | Durasi dipakai (jam) |
|---|---|---|
| S2_Front_Top | 100 | 19.1 |
| S2_Middle_Middle | 100 | 19.05 |
| S6_Front_Bottom | 54 | 9.88 |

## Per sensor

| Sensor | Mentah | Dipakai mulai | Dipakai sampai | Jam | Celah mentah terbesar (menit) | Dipotong |
|---|---|---|---|---|---|---|
| S1_Front_Middle | 2663 | 2019-03-12 12:28 | 2019-03-20 04:43 | 184.25 | 12 | ya |
| S1_Front_Top | 1699 | 2019-03-12 12:30 | 2019-03-18 21:58 | 153.47 | 12 | tidak |
| S1_Middle_Middle | 1300 | 2019-03-12 12:26 | 2019-03-19 10:08 | 165.7 | 22 | ya |
| S1_Middle_Top | 3599 | 2019-03-12 12:30 | 2019-03-18 08:01 | 139.52 | 12 | ya |
| S1_Rear_Bottom | 1118 | 2019-03-12 12:29 | 2019-03-19 07:17 | 162.8 | 22 | ya |
| S1_Rear_Middle | 1230 | 2019-03-12 12:29 | 2019-03-19 15:46 | 171.28 | 22 | ya |
| S1_Rear_Top | 2964 | 2019-03-12 12:26 | 2019-03-19 08:04 | 163.63 | 12 | ya |
| S2_Front_Bottom | 2171 | 2019-04-04 03:07 | 2019-04-08 02:55 | 95.8 | 22 | ya |
| S2_Front_Middle | 2414 | 2019-04-04 03:03 | 2019-04-07 04:22 | 73.32 | 22 | ya |
| S2_Front_Top | 100 | 2019-04-04 03:04 | 2019-04-04 22:10 | 19.1 | 22 | tidak |
| S2_Middle_Bottom | 259 | 2019-04-04 03:04 | 2019-04-06 04:13 | 49.15 | 22 | tidak |
| S2_Middle_Middle | 100 | 2019-04-04 03:04 | 2019-04-04 22:07 | 19.05 | 22 | tidak |
| S2_Middle_Top | 1320 | 2019-04-04 03:07 | 2019-04-06 03:16 | 48.15 | 22 | ya |
| S2_Rear_Bottom | 1105 | 2019-04-04 03:07 | 2019-04-07 10:42 | 79.58 | 22 | ya |
| S2_Rear_Middle | 827 | 2019-04-04 03:07 | 2019-04-06 17:18 | 62.18 | 22 | ya |
| S2_Rear_Top | 1008 | 2019-04-04 03:03 | 2019-04-06 10:08 | 55.08 | 22 | ya |
| S3_Front_Bottom | 1490 | 2019-07-09 08:59 | 2019-07-16 08:08 | 167.15 | 22 | ya |
| S3_Front_Middle | 952 | 2019-07-09 08:58 | 2019-07-16 07:32 | 166.57 | 22 | ya |
| S3_Front_Top | 1094 | 2019-07-09 09:09 | 2019-07-16 12:48 | 171.65 | 22 | ya |
| S3_Middle_Bottom | 844 | 2019-07-09 08:58 | 2019-07-15 08:12 | 143.23 | 22 | ya |
| S3_Middle_Middle | 1960 | 2019-07-09 08:57 | 2019-07-16 01:55 | 160.97 | 22 | ya |
| S3_Middle_Top | 1952 | 2019-07-09 08:56 | 2019-07-19 02:22 | 233.43 | 22 | ya |
| S3_Rear_Bottom | 1173 | 2019-07-09 08:57 | 2019-07-15 05:56 | 140.98 | 22 | ya |
| S3_Rear_Middle | 1999 | 2019-07-09 08:57 | 2019-07-16 01:14 | 160.28 | 22 | ya |
| S3_Rear_Top | 1666 | 2019-07-09 08:58 | 2019-07-18 04:29 | 211.52 | 22 | ya |
| S4_Front_Bottom | 922 | 2019-07-09 08:57 | 2019-07-15 09:38 | 144.68 | 22 | ya |
| S4_Front_Middle | 2027 | 2019-07-09 08:56 | 2019-07-15 10:33 | 145.62 | 22 | ya |
| S4_Front_Top | 2019 | 2019-07-09 09:08 | 2019-07-15 14:57 | 149.82 | 22 | ya |
| S4_Middle_Bottom | 916 | 2019-07-09 09:12 | 2019-07-13 04:14 | 91.03 | 22 | ya |
| S4_Middle_Middle | 1316 | 2019-07-09 09:11 | 2019-07-13 09:10 | 95.98 | 22 | ya |
| S4_Middle_Top | 811 | 2019-07-09 09:10 | 2019-07-14 10:23 | 121.22 | 22 | ya |
| S4_Rear_Bottom | 930 | 2019-07-09 09:13 | 2019-07-15 08:12 | 142.98 | 22 | ya |
| S4_Rear_Middle | 1287 | 2019-07-09 09:13 | 2019-07-15 16:35 | 151.37 | 22 | ya |
| S4_Rear_Top | 709 | 2019-07-09 09:12 | 2019-07-14 21:17 | 132.08 | 22 | tidak |
| S5_Front_Bottom | 1276 | 2019-07-10 10:24 | 2019-07-17 02:22 | 159.97 | 22 | ya |
| S5_Front_Middle | 839 | 2019-07-10 10:24 | 2019-07-17 01:17 | 158.88 | 22 | tidak |
| S5_Front_Top | 925 | 2019-07-10 10:24 | 2019-07-17 09:22 | 166.97 | 22 | ya |
| S5_Middle_Bottom | 1012 | 2019-07-10 10:41 | 2019-07-18 07:23 | 188.7 | 22 | ya |
| S5_Middle_Middle | 1145 | 2019-07-10 10:32 | 2019-07-18 12:31 | 193.98 | 22 | ya |
| S5_Middle_Top | 1036 | 2019-07-10 10:19 | 2019-07-18 06:49 | 188.5 | 22 | ya |
| S5_Rear_Bottom | 1885 | 2019-07-10 10:22 | 2019-07-18 11:19 | 192.95 | 114 | ya |
| S5_Rear_Middle | 1047 | 2019-07-10 10:33 | 2019-07-18 01:50 | 183.28 | 22 | ya |
| S5_Rear_Top | 1041 | 2019-07-10 10:22 | 2019-07-18 06:47 | 188.42 | 22 | ya |
| S6_Front_Bottom | 54 | 2019-07-10 10:39 | 2019-07-10 20:32 | 9.88 | 22 | tidak |
| S6_Front_Middle | 2054 | 2019-07-10 10:18 | 2019-07-15 11:16 | 120.97 | 22 | ya |
| S6_Front_Top | 1992 | 2019-07-10 10:22 | 2019-07-16 07:52 | 141.5 | 22 | ya |
| S6_Middle_Bottom | 781 | 2019-07-10 10:25 | 2019-07-14 18:32 | 104.12 | 22 | ya |
| S6_Middle_Middle | 605 | 2019-07-10 10:25 | 2019-07-14 05:21 | 90.93 | 22 | ya |
| S6_Middle_Top | 1003 | 2019-07-10 10:25 | 2019-07-14 13:37 | 99.2 | 22 | ya |
| S6_Rear_Bottom | 1721 | 2019-07-10 10:27 | 2019-07-15 00:05 | 109.63 | 22 | ya |
| S6_Rear_Middle | 974 | 2019-07-10 10:27 | 2019-07-14 11:34 | 97.12 | 22 | ya |
| S6_Rear_Top | 995 | 2019-07-10 10:26 | 2019-07-14 02:33 | 88.12 | 22 | ya |

## Aturan pembersihan

1. Suhu dikonversi dari °F ke °C.
2. Rekaman dipotong saat pencatat keluar dari rantai dingin: setelah pernah ≤ 4 °C, suhu bertahan > 10 °C selama minimal 2 jam.
3. Grid 5 menit memakai bacaan terakhir yang sudah ada (maksimal berumur 25 menit), tanpa interpolasi, supaya tidak ada informasi masa depan yang bocor.
4. Fase `precooling` berlaku sampai sensor pertama kali dingin; sesudahnya `cold_chain`.
5. Potongan manual: `S6_Rear_Bottom` sebelum 2019-07-15 00:15 (bertahan 4-9,5 °C lebih dari 8 hari setelah sensor lain diturunkan).

## Limitasi

- Hanya 6 pengiriman stroberi di Amerika Serikat; tidak ada data ikan maupun rute Indonesia.
- Aturan pemotongan (nomor 2) adalah heuristik tim, bukan anotasi penulis dataset. Excursion nyata yang lebih panas dari ambang dan berlangsung lama ikut terbuang.
- Sensor berinterval 10 menit mengulang nilai pada grid 5 menit; kolom `age_min` menandainya.
- Zona waktu stempel tidak dinyatakan pada berkas mentah; jam harian dipakai apa adanya.
- Akurasi pencatat ±1 °C (PRD §12.1).
- Rentang per pengiriman setelah pemotongan dapat melebihi 2 hari 1 jam sampai 6 hari 14 jam yang dicantumkan PRD §12.1, karena sebagian sensor tetap dingin lebih lama daripada sensor lain.
- Tidak ada label kejadian (pintu dibuka atau kerusakan pendingin); excursion hanya berbasis ambang suhu.
