---
title: KRIO
---

# KRIO

**Sistem pemantauan rantai dingin prediktif untuk distributor hasil laut.**

KRIO memberi peringatan **sebelum** ikan rusak, bukan sesudahnya. Sistem membaca suhu boks pendingin terus-menerus, memprakirakan suhu 30 dan 60 menit ke depan, menghitung sisa umur simpan produk, dan membedakan pintu yang dibuka dari kegagalan pendingin. Operator juga bisa melampirkan foto mata ikan sebagai bukti visual kesegaran.

[Mulai dari dokumentasi]({{ '/dokumentasi/' | relative_url }}) · [Menjalankan secara lokal]({{ '/dokumentasi/memulai' | relative_url }}) · [Kode di GitHub](https://github.com/ZiramBayam/KRIO)

---

## Project Senior Project TI

**Kelompok Manut**

| Nama | NIM | Peran |
|---|---|---|
| Ramzi Alfito Rizky | 24/540550/TK/60008 | Project Manager |
| Dien Muhammad Scientivan Kurniapramono | 24/533571/TK/59114 | UI/UX Designer dan Software Engineer |
| Yohanes Anthony Saputra | 24/536237/TK/59524 | AI Engineer dan Cloud Engineer |

Departemen Teknologi Elektro dan Teknologi Informasi \
Fakultas Teknik, Universitas Gadjah Mada

## Latar belakang dan permasalahan

Kajian *Food Loss and Waste* Kementerian PPN/Bappenas (2021) mencatat Indonesia menghasilkan 23–48 juta ton kehilangan dan sampah pangan per tahun sepanjang 2000–2019, setara 115–184 kg per kapita per tahun. Potensi kerugian ekonominya Rp213–551 triliun per tahun, atau 4–5% dari Produk Domestik Bruto nasional. Sebagian kehilangan itu terjadi pada tahap distribusi dan penyimpanan, tahap yang bergantung langsung pada kualitas rantai dingin.

Ikan segar termasuk komoditas paling rentan. Umur simpannya hanya 2–10 hari tergantung spesies, beban bakteri awal, dan kondisi suhu. Menaikkan suhu penyimpanan dari 0 °C ke 10 °C memangkas umur simpan menjadi kurang dari setengahnya.

Distributor umumnya masih memeriksa suhu secara manual dan berkala. Jeda panjang yang tidak terpantau terjadi terutama pada malam hari dan selama kendaraan dalam perjalanan. Solusi otomatis di pasar dirancang untuk korporasi dengan biaya yang tidak terjangkau pelaku usaha kecil.

Tiga pertanyaan yang ingin dijawab:

1. Bagaimana merancang pemantauan rantai dingin yang bekerja terus-menerus selama distribusi, termasuk di wilayah dengan kualitas jaringan terbatas?
2. Bagaimana memanfaatkan kecerdasan buatan untuk memprediksi pelanggaran ambang suhu dan mengestimasi sisa umur simpan, sehingga pencegahan dapat dilakukan sebelum kerusakan terjadi?
3. Bagaimana menyajikannya dalam aplikasi web yang terjangkau dan dapat dioperasikan tanpa keahlian teknis khusus?

## Ide solusi

KRIO memprediksi suhu 30–60 menit ke depan dan menerjemahkannya menjadi estimasi sisa umur simpan, sehingga distributor dapat bertindak selagi barang masih dapat diselamatkan. Segmen MVP adalah distributor ikan segar dan hasil laut dengan rantai dingin 0–4 °C.

| Kode | Fitur | Ringkasan |
|---|---|---|
| F1 | Pemantauan suhu real-time | Dasbor perangkat, grafik suhu, peta armada, status online/offline |
| F2 | Peringatan dini prediktif | Prakiraan 30 dan 60 menit, alert saat suhu diprakirakan keluar rentang |
| F3 | Estimasi sisa umur simpan | Model Arrhenius dan Time-Temperature Integration |
| F4 | Deteksi anomali berbasis residual | Membedakan pintu dibuka dari kegagalan pendingin |
| F5 | Laporan compliance otomatis | PDF per pengiriman dengan Mean Kinetic Temperature |
| F6 | Store-and-forward dan sinkronisasi | Riwayat tetap utuh saat melewati wilayah tanpa sinyal |
| F7 | Manajemen perangkat, produk, dan pengiriman | Termasuk pengguna dan kunci per perangkat |
| F8 | Deteksi kualitas visual ikan | Foto mata ikan dari ponsel, klasifikasi kesegaran sebagai indikasi |

Penjelasan tiap fitur ada di halaman [Fitur]({{ '/dokumentasi/fitur' | relative_url }}).

Konektivitas dirancang hybrid: LoRaWAN untuk titik statis seperti cold storage, seluler untuk boks yang bergerak bersama armada. Karena tim tidak memiliki perangkat keras, telemetri berasal dari **device emulator** yang memakai kontrak payload yang sama dengan firmware nyata. Di demo, telemetri masuk lewat API FastAPI ke PostgreSQL dan ditampilkan pada dasbor Next.js yang berjalan di satu VPS. Rencana awal memakai layanan terkelola Azure, dan alasan perubahannya ada di [catatan hosting]({{ '/docs/demo/hosting' | relative_url }}).

## Tampilan demo

Tangkapan layar berikut diambil dari situs demo [krio.scientivan.dev](https://krio.scientivan.dev/) pada 5 Desember 2026.

| | |
|---|---|
| ![Beranda situs demo]({{ '/docs/demo/tampilan/01-beranda.jpg' | relative_url }}) | ![Simulasi prediksi suhu saat pendingin gagal]({{ '/docs/demo/tampilan/02-simulasi-prediksi.jpg' | relative_url }}) |
| Beranda: pantau suhu boks ikan dari gudang hingga tujuan | Simulasi prediksi suhu: pada kondisi pendingin gagal, prakiraan 30 dan 60 menit melewati ambang 4 °C (data ilustrasi) |
| ![Dasbor armada]({{ '/docs/demo/tampilan/04-dasbor-armada.jpg' | relative_url }}) | ![Detail pengiriman]({{ '/docs/demo/tampilan/05-detail-pengiriman.jpg' | relative_url }}) |
| Dasbor armada: suhu rata-rata, kepatuhan, peta armada, dan pengiriman aktif | Detail pengiriman: status, peringatan kritis, tindakan selesaikan atau batalkan, dan grafik suhu |
| ![Daftar peringatan]({{ '/docs/demo/tampilan/06-peringatan.jpg' | relative_url }}) | ![Halaman masuk]({{ '/docs/demo/tampilan/03-masuk.jpg' | relative_url }}) |
| Peringatan: tingkat keparahan, saran tindakan, dan tombol tandai ditangani; alert hasil simulasi diberi label "Simulasi" | Halaman masuk untuk akun Pemilik, Admin, dan Hanya lihat |

Tangkapan layar bukti dari 30 November 2026 ada di halaman [Demo dan deployment]({{ '/dokumentasi/demo-dan-deployment' | relative_url }}).

## Status proyek

| Komponen | Status |
|---|---|
| Dasbor, API, emulator, alerting, umur simpan | Berjalan di demo VPS |
| Prakiraan suhu LightGBM | Dipakai. MAE set uji 0,173 °C (30 menit) dan 0,298 °C (60 menit), memenuhi target PRD |
| Waktu peringatan dini | **Belum** memenuhi target PRD (≥70% kejadian dengan lead ≥30 menit); alarm palsu memenuhi target |
| Klasifikasi kesegaran ikan (`cv-eye-v4`) | Aktif sebagai indikasi, bukan penentu keamanan pangan; macro-F1 0,44–0,68 pada dataset yang tidak ikut melatihnya |
| Firmware ESP32 dan provisioning Azure | Di luar scope, belum diimplementasikan |

Angka dan batasannya dibahas di halaman [Komponen AI]({{ '/dokumentasi/ai' | relative_url }}).

## Dokumentasi

| Halaman | Isi |
|---|---|
| [Ikhtisar dokumentasi]({{ '/dokumentasi/' | relative_url }}) | Peta seluruh dokumentasi |
| [Memulai]({{ '/dokumentasi/memulai' | relative_url }}) | Menjalankan backend, dasbor, dan emulator secara lokal; konfigurasi; pengujian |
| [Arsitektur]({{ '/dokumentasi/arsitektur' | relative_url }}) | Komponen, aliran data, kontrak telemetri, skema basis data, struktur repositori |
| [Fitur]({{ '/dokumentasi/fitur' | relative_url }}) | F1–F8, jenis alert, aturan peredaman, peran pengguna |
| [Komponen AI]({{ '/dokumentasi/ai' | relative_url }}) | Prakiraan, anomali, umur simpan, computer vision, dan hasilnya |
| [API]({{ '/dokumentasi/api' | relative_url }}) | Kelompok endpoint, autentikasi, contoh pemakaian |
| [Demo dan deployment]({{ '/dokumentasi/demo-dan-deployment' | relative_url }}) | VPS, runbook, bukti demo, CI |
| [PRD v1.2]({{ '/docs/PRD_KRIO_v1.2' | relative_url }}) | Dokumen kebutuhan produk lengkap |

## Analisis kompetitor

| Kompetitor | Jenis | Kelebihan | Kekurangan | Posisi KRIO |
|---|---|---|---|---|
| **Controlant** | Langsung | Rekam jejak kuat pada distribusi vaksin internasional; perangkat tervalidasi standar farmasi | Biaya berlangganan sangat tinggi; onboarding panjang; tanpa dukungan dan antarmuka lokal | Menyasar distributor hasil laut Indonesia dengan perangkat berbiaya rendah dan antarmuka berbahasa Indonesia |
| **Tive** | Langsung | Tracker mandiri dengan seluler bawaan; multi-parameter dalam satu perangkat | Biaya per perangkat tinggi untuk pengiriman harian jarak pendek; analitik berorientasi pelaporan kejadian | Diferensiasi pada lapisan prediksi: Tive melaporkan excursion sudah terjadi, KRIO memperingatkan 30–60 menit sebelumnya |
| **Data logger konvensional** (Elitech, Testo) | Tidak langsung | Perangkat murah dan mudah didapat; tanpa biaya langganan | Data baru terbaca setelah pengiriman selesai; tanpa peringatan dini; pelaporan manual | Logger bersifat forensik, KRIO bersifat preventif |
| **Antares (Telkom IoT)** | Tidak langsung, lokal | Penyedia lokal; terintegrasi infrastruktur seluler Telkom; harga sesuai pasar Indonesia | Platform horizontal, bukan solusi rantai dingin siap pakai; tanpa model umur simpan maupun prediksi | Antares menyediakan pipa datanya, KRIO menyediakan jawabannya |
| **Pemeriksaan manual** (status quo) | Tidak langsung | Tanpa biaya; tidak perlu belajar apa pun | Malam hari dan waktu perjalanan tidak terpantau; tanpa bukti tertulis; kerugian tak pernah terukur | Tier gratis dan laporan compliance membuat kerugian yang selama ini tak terlihat menjadi terukur |

---

## Gantt chart: rencana pengerjaan 1 semester

Legenda: █ pertemuan saat kegiatan berjalan · sel kosong = tidak berjalan

| Kegiatan | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | 11 | 12 |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| Brainstorming & riset kebutuhan | █ | █ | █ | | | | | | | | | |
| Perancangan sistem & desain UI/UX | | | █ | █ | █ | | | | | | | |
| Pengembangan MVP | | | | | █ | █ | █ | █ | | | | |
| Pengembangan V1 | | | | | | | | █ | █ | █ | | |
| Pengembangan V2 | | | | | | | | | | █ | █ | █ |
| Pengujian & demo akhir | | | | | | | | | | | █ | █ |

**Penanda rilis:** MVP selesai pertemuan 8 · V1 selesai pertemuan 10 · V2 selesai pertemuan 12.
