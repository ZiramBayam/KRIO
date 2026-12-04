# Evaluasi waktu peringatan dini

Reproduksi dengan `PYTHONPATH=.:services python -m ml.scripts.eval_lead_time`.

**Data nyata.** Sembilan pencatat suhu pada pengiriman 6 Dataset A, set uji produksi. Setiap pencatat dihitung sebagai satu perangkat. Prapendinginan masih menjadi riwayat model. Rekaman setelah pencatat keluar dari rantai dingin dipotong dengan aturan preparasi Dataset A. Jam asli berkas dipertahankan sebagai jam model dengan zona UTC untuk replay.

**Pengukuran.** Setiap bacaan baru memicu prakiraan 30 dan 60 menit. Kejadian adalah transisi teramati dari suhu ≤4 °C ke >4 °C dengan selang antarbaca maksimal 25 menit. Alarm dapat terbit ketika suhu masih aman, dengan peredaman 30 menit per perangkat. Lead dihitung dari alarm pertama pada episode aman yang sama, maksimal 60 menit sebelum kejadian. Kejadian tanpa alarm diberi lead 0 dan tetap masuk denominator serta median. Kenaikan curam berarti lereng suhu terukur pada jendela terakhir 15 menit setidaknya 1 °C per 15 menit. Minggu-perangkat stabil menjumlahkan durasi antarbaca saat kedua ujungnya ≤4 °C. Alarm palsu berarti tidak ada pelanggaran dalam 60 menit berikutnya saat tindak lanjut terukur cukup.

| Metode | Kejadian | Lead ≥30 menit | Median (menit) | Kejadian curam | Curam dengan lead ≥30 menit | Alarm palsu | Minggu-perangkat stabil | Alarm palsu per minggu-perangkat |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Model produksi | 14 | 0.0% | 0.0 | 5 | 0.0% | 0 | 4.380 | 0.00 |
| Persistence | 14 | 0.0% | 0.0 | 5 | 0.0% | 0 | 4.380 | 0.00 |
| Newton | 14 | 7.1% | 0.0 | 5 | 0.0% | 0 | 4.380 | 0.00 |
| Tren linear 15 menit | 14 | 42.9% | 10.5 | 5 | 0.0% | 31 | 4.380 | 7.08 |
| Hibrida (uji offline) | 14 | 42.9% | 10.5 | 5 | 0.0% | 31 | 4.380 | 7.08 |

**Target PRD model produksi.** Target ≥70% dengan lead ≥30 menit tidak tercapai. Target ≤1 alarm palsu per minggu-perangkat tercapai.

Kandidat hibrida memilih nilai terbesar antara prakiraan produksi dan proyeksi tren naik 15 menit dengan batas 0,05 °C/menit. Angkanya berasal dari uji offline pada set yang sama. Hasil perlu diukur ulang pada pengiriman nyata independen sebelum keputusan produksi.

| Pencatat | Bacaan | Kejadian | Kenaikan curam |
|---|---:|---:|---:|
| S6_Front_Bottom | 54 | 0 | 0 |
| S6_Front_Middle | 638 | 1 | 1 |
| S6_Front_Top | 748 | 3 | 0 |
| S6_Middle_Bottom | 544 | 1 | 0 |
| S6_Middle_Middle | 476 | 1 | 0 |
| S6_Middle_Top | 517 | 3 | 1 |
| S6_Rear_Bottom | 599 | 1 | 0 |
| S6_Rear_Middle | 511 | 3 | 2 |
| S6_Rear_Top | 468 | 1 | 1 |
