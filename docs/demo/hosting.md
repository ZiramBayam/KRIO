# Hosting demo KRIO

Demo KRIO berjalan pada satu VPS pribadi milik anggota tim, dengan persetujuan
asisten praktikum. Dokumen ini mencatat rencana awal, alasan perubahannya,
susunan komponen di VPS, dan arah pengembangan KRIO. Cara mengoperasikan VPS
ada di [runbook](runbook.md).

## Rencana awal

Worksheet Week 2 (Lab 2.4) merencanakan KRIO di Microsoft Azure. Telemetri
emulator masuk melalui Azure IoT Hub dan diproses Azure Functions (`fn_ingest`,
`fn_alerting`). Data disimpan di Azure Database for PostgreSQL (B1ms), aplikasi
web di App Service, dan berkas laporan di Blob Storage. Rencana itu kemudian
disederhanakan menjadi satu VM Azure yang menjalankan seluruh komponen, karena
pendaftaran resource provider untuk layanan terkelola ditolak pada subscription
lab.

## Kendala

1. VM Azure sempat dibuat pada subscription `DTETI-LabIT`. Subscription itu
   ternyata bukan tempat yang dimaksudkan untuk proyek ini, sehingga keenam
   resource-nya (VM, disk, NIC, IP publik, NSG, dan VNet) dihapus.
2. Tenant Azure UGM 365 milik anggota tim belum memiliki subscription aktif.
   Kredit Azure for Students belum dapat dipakai.
3. Karena kedua hal itu, tim tidak memiliki cloud provider yang dapat digunakan
   menjelang demo.

## Keputusan

Seluruh komponen demo di-host pada VPS pribadi milik Dien. Asisten praktikum
menyetujui penggunaan VPS ini pada 30 November 2026. Tim menetapkan VPS
sebagai target pengembangan KRIO. Azure tercatat sebagai bagian dari
riwayat perencanaan.

VPS ini tetap merupakan layanan cloud dengan model IaaS. Penyedia VPS mengelola
perangkat keras dan jaringan fisik, sedangkan tim mengelola sistem operasi,
PostgreSQL, dan aplikasi. Model ini sama dengan VM Azure pada rencana satu VM.
Perbedaannya, layanan PaaS pada rencana awal (IoT Hub, Functions, PostgreSQL
terkelola, App Service, dan Blob Storage) diganti komponen yang dipasang sendiri
di VPS.

## Komponen di VPS

| Komponen | Implementasi di VPS | Pengganti dari rencana awal |
|---|---|---|
| Perangkat IoT | Service `krio-emulator`, tiga perangkat demo mengirim telemetri real-time | Perangkat yang terdaftar di Azure IoT Hub |
| Ingest | `POST /api/ingest` di API, autentikasi HMAC per perangkat (`X-Device-Key`) | IoT Hub dan Azure Function `fn_ingest` |
| Backend | Service `krio-api` (FastAPI), termasuk pemindai alert dan panel Simulasi | App Service dan Azure Function `fn_alerting` |
| Frontend | Hasil export statis Next.js di `/var/www/krio` | App Service |
| Basis data | PostgreSQL 18 di VPS, hanya mendengarkan `127.0.0.1` | Azure Database for PostgreSQL B1ms |
| Penyimpanan | Disk VPS, backup harian `pg_dump` di `/var/backups/krio` | Blob Storage dan backup terkelola |
| Gerbang web | Caddy dengan HTTPS otomatis pada subdomain milik tim | Domain App Service |

VPS yang sama juga menjalankan aplikasi lain. Karena itu, KRIO berjalan sebagai
user `krio` tersendiri, memakai database dan role PostgreSQL tersendiri, dan
hanya menambahkan satu file site Caddy di `/etc/caddy/sites/krio.caddy`.
Konfigurasi Caddy selalu divalidasi sebelum dimuat ulang.

```text
Browser penguji → Caddy (HTTPS) → Dashboard statis
                        ↓
                   API FastAPI → PostgreSQL ← Backup harian
                     ↑     ↑
   krio-emulator ────┘     └──── Panel Simulasi
   (telemetri real-time)        (skenario dipercepat)
```

1. `krio-emulator` mengirim telemetri ketiga perangkat ke `POST /api/ingest`
   setiap 5 menit (seluler) atau 10 menit (LoRa), sehingga dashboard selalu
   menampilkan data terbaru.
2. Operator dapat menjalankan skenario dari panel Simulasi. Selama skenario
   berjalan pada satu perangkat, ingest mengabaikan telemetri lain untuk
   perangkat itu, sehingga data emulator tidak bercampur dengan skenario.
3. Pemindai alert membaca data secara berkala dan menyimpan alert di PostgreSQL.
   Dashboard membaca suhu, status, grafik, dan alert melalui API.

## Pemakaian sumber daya

Diukur di VPS pada 30 November 2026, setelah deploy pertama. VPS memiliki
2 vCPU, RAM 3,7 GB, dan disk 38 GB.

| Sumber daya | Dipakai KRIO | Sisa di VPS |
|---|---|---|
| CPU | Di bawah 2% saat berjalan normal; satu core penuh selama sekitar satu menit saat build dashboard | Load average 0,02 sampai 0,06 |
| RAM | Sekitar 200 MB (API sekitar 70 MB, emulator sekitar 27 MB, PostgreSQL sekitar 100 MB) | Sekitar 2,5 GB tersedia |
| Disk | Sekitar 1 GB (repository dengan `node_modules` dan `.venv` 696 MB, cache npm 141 MB, paket PostgreSQL sekitar 50 MB, data 43 MB) | Sekitar 21,8 GB |

Pertumbuhan data dari emulator sekitar 720 pembacaan per hari untuk tiga
perangkat, jauh di bawah 1 MB per hari. Backup menyimpan tujuh salinan terakhir.

## Konsekuensi

1. Demo tidak menunjukkan layanan PaaS. Bagian komputasi awan yang dapat
   dibuktikan adalah IaaS (VPS) serta CI/CD di GitHub Actions dan GitHub Pages.
2. Backup tersimpan di disk yang sama dengan database. Jika disk VPS rusak,
   backup ikut hilang. Risiko ini diterima untuk masa demo.
3. Akses SSH ke VPS juga memberi akses ke aplikasi lain milik pemilik VPS,
   sehingga deploy dilakukan oleh pemilik VPS.
4. Kode tidak bergantung pada penyedia VPS. Skrip di `infra/vm/` dapat dijalankan
   pada VM Ubuntu yang memenuhi prasyarat di runbook.

## Rancangan saat produk siap digunakan

Gunakan kontrak telemetri dan API yang sudah ada sebagai dasar. Pisahkan
komponen ketika volume data, kebutuhan berbagi berkas, kebutuhan pemulihan,
atau jumlah layanan membuat pemisahan bermanfaat. Rancangan ini menerapkan
kebutuhan produk dari [PRD](../PRD_KRIO_v1.2.md) pada arsitektur VPS.

| Komponen | Rancangan produksi | Pertimbangan |
|---|---|---|
| Perangkat dan ingest | Sensor seluler mengirim ke `POST /api/ingest`. Sensor LoRaWAN di cold storage mengirim lewat gateway dan Network Server yang menerjemahkan payload sebelum meneruskannya ke ingest. | Sensor berada di lokasi fisik pengiriman. Setiap perangkat punya identitas sendiri dan ingest tetap memvalidasi kontrak `krio.telemetry.v1`. |
| API dan dashboard | Caddy menyajikan dashboard dan meneruskan permintaan API melalui HTTPS. API menangani autentikasi, pembatasan akses tenant, dan akses ke data. | Akses browser dan pengiriman telemetri punya kebutuhan autentikasi berbeda. |
| Basis data | PostgreSQL di VPS menyimpan telemetri, perangkat, produk, pengiriman, alert, dan metadata berkas. | API dan proses terjadwal menggunakan koneksi lokal dengan autentikasi PostgreSQL. |
| Pekerjaan terjadwal | Jalankan pemindaian alert, forecast, dan perhitungan umur simpan lewat proses terjadwal. Pisahkan proses dari API saat beban atau kebutuhan penjadwalannya meningkat. | Pemrosesan telemetri dan respons ke pengguna dapat berkembang dengan laju berbeda. |
| Berkas | Simpan PDF laporan dan foto ikan di disk persisten VPS. Artefak model forecast dibaca dari repositori. | PostgreSQL menyimpan metadata dan referensi berkas. API memeriksa akses tenant saat menyajikan laporan. Pekerjaan PDF dilacak di [#68](https://github.com/ZiramBayam/KRIO/issues/68). |
| Notifikasi | Tampilkan alert di dashboard. Kirim email peringatan `warning` dan `critical` melalui SMTP dari VPS. | Email ditujukan ke owner dan admin dalam tenant perangkat. Pekerjaan SMTP dilacak di [#63](https://github.com/ZiramBayam/KRIO/issues/63). |

```text
Sensor seluler ──────────────────────────────┐
Sensor LoRaWAN → Gateway → Network Server ───┴→ Ingest → PostgreSQL
                                                         ↕        ↕
                                  Pemrosesan terjadwal ←─┘        API ↔ Dashboard
                                           │                      ↕
                                           └→ Notifikasi     Penyimpanan berkas
```

1. Ingest menerima pesan perangkat, memvalidasi identitas dan format, lalu
   menyimpan pembacaan dengan waktu pengukuran aslinya. Data yang dikirim ulang
   setelah koneksi pulih mengikuti aturan deduplikasi.
2. Proses terjadwal membaca telemetri dan menulis hasil forecast, perhitungan
   umur simpan, serta alert ke PostgreSQL saat fitur-fitur itu sudah terintegrasi.
   Alert yang memenuhi aturan notifikasi bisa dikirim ke layanan email.
3. API mengambil data dari PostgreSQL untuk dashboard. Saat fitur laporan atau
   foto dipakai, API menyimpan berkas di penyimpanan yang dipilih dan mencatat
   referensinya di PostgreSQL. API memeriksa akses sebelum menyajikan berkas.
4. Saat deployment berkembang, verifikasi bahwa backup PostgreSQL dan berkas
   benar-benar dapat dipulihkan, lalu pantau ingest, alert, dan uptime API.
