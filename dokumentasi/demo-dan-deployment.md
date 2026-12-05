---
title: Demo dan deployment
---

# Demo dan deployment

[← Dokumentasi]({{ '/dokumentasi/' | relative_url }})

## Susunan demo

Seluruh komponen demo berjalan pada satu VPS Ubuntu milik anggota tim, dengan persetujuan asisten praktikum pada 30 November 2026. VPS ini layanan cloud model IaaS: penyedia mengelola perangkat keras dan jaringan, tim mengelola sistem operasi, PostgreSQL, dan aplikasi.

| Komponen | Implementasi | Pengganti dari rencana awal |
|---|---|---|
| Perangkat IoT | Service `krio-emulator`, tiga perangkat demo | Perangkat di Azure IoT Hub |
| Ingest | `POST /api/ingest`, autentikasi HMAC per perangkat | IoT Hub dan `fn_ingest` |
| Backend | Service `krio-api` (FastAPI), termasuk pemindai alert dan panel Simulasi | App Service dan `fn_alerting` |
| Frontend | Ekspor statis Next.js di `/var/www/krio` | App Service |
| Basis data | PostgreSQL 18, hanya mendengarkan `127.0.0.1` | Azure Database for PostgreSQL |
| Penyimpanan | Disk VPS, backup harian `pg_dump` | Blob Storage |
| Gerbang web | Caddy dengan HTTPS otomatis | Domain App Service |

Karena VPS juga menjalankan aplikasi lain, KRIO memakai user, database, dan role PostgreSQL tersendiri, dan hanya menambahkan satu file site Caddy. Semua service memakai `Restart=always` atau timer `Persistent=true`, sehingga hidup lagi setelah VPS restart. Latar belakang keputusannya ada di [hosting demo]({{ '/docs/demo/hosting' | relative_url }}).

## Pemasangan dan deploy

Ringkasnya (langkah lengkap ada di [runbook]({{ '/docs/demo/runbook' | relative_url }})):

```bash
# pemasangan pertama, sekali, sebagai admin dengan sudo
sudo bash infra/vm/bootstrap.sh main

# deploy versi terbaru
sudo /home/krio/KRIO/infra/vm/deploy.sh main
```

`bootstrap.sh` memasang PostgreSQL, membuat user `krio`, membuat database dan secret acak di `/etc/krio/krio.env`, meng-clone repositori, menjalankan `deploy.sh`, lalu mengisi data seed. `deploy.sh` menarik branch, memasang dependensi, menjalankan migrasi, membangun dasbor, memasang unit systemd, me-restart API dan emulator, lalu memasang site Caddy. Konfigurasi Caddy divalidasi lebih dulu, dan bila tidak valid, file site KRIO dihapus tanpa menyentuh site lain.

Secret disimpan di `/etc/krio/krio.env` (mode 640) dan tidak pernah masuk repositori.

## Cek kondisi

```bash
systemctl status krio-api krio-emulator --no-pager
sudo journalctl -u krio-api -n 100 --no-pager
systemctl list-timers 'krio-*'
curl -s http://127.0.0.1:8000/api/health
```

Backup tersimpan di `/var/backups/krio` (tujuh salinan terakhir) dan dijalankan timer tiap hari pukul 19.00 UTC (02.00 WIB). Partisi tabel `readings` dibuat oleh timer tiap tanggal 1 dan saat boot. Prosedur restore ada di runbook.

## Bukti demo

Diambil pada 30 November 2026 setelah data demo direset dan diisi ulang dengan seed.

| Bukti | Yang dibuktikan |
|---|---|
| ![Kesehatan API]({{ '/docs/demo/bukti/01-health.png' | relative_url }}) | `GET /api/health` membalas `{"status":"ok"}`: API berjalan dan dapat diakses publik lewat HTTPS |
| ![Halaman masuk]({{ '/docs/demo/bukti/02-login.jpg' | relative_url }}) | Dasbor tersaji dari VPS melalui Caddy |
| ![Pemantauan]({{ '/docs/demo/bukti/04-dashboard.jpg' | relative_url }}) | Data emulator real-time terbaca dari database |
| ![Simulasi pintu dibuka]({{ '/docs/demo/bukti/05-simulasi-pintu-dibuka.jpg' | relative_url }}) | Alur emulator, ingest, PostgreSQL, pemindai alert, dan dasbor tersambung; alert muncul pada simulasi pintu dibuka |
| ![Prediksi suhu]({{ '/docs/demo/bukti/06-prediksi-suhu.jpg' | relative_url }}) | Prediksi 30 dan 60 menit dari model LightGBM tampil di detail boks |

Hasil query database, status service, dan jadwal timer ada di [`03-database.txt`]({{ '/docs/demo/bukti/03-database.txt' | relative_url }}). Bukti uji aturan ambang dan offline (laporan 3) ada di [halaman bukti laporan 3]({{ '/docs/laporan-03/' | relative_url }}).

## Integrasi berkelanjutan

| Workflow | Fungsi |
|---|---|
| `main.yml` | Membangun situs ini dengan Jekyll dari root repositori (tema Cayman) dan menerbitkannya ke GitHub Pages saat ada push ke `main`. Pada pull request, hanya membangun |
| `migrate.yml` | Menjalankan migrasi basis data saat berkas di `services/ingest/alembic/` atau `services/ingest/db/migrations/` berubah di `main` |

## Batasan

- Tanpa perangkat keras. Firmware ESP32 di luar scope, dan `firmware/` hanya sketsa referensi.
- Data demo berasal dari emulator dan ditandai sebagai data demo di antarmuka.
- Jalur Azure (IoT Hub, Functions, Blob Storage) tidak diimplementasikan, dan `infra/` belum berisi provisioning.
- Sensor LoRaWAN di cold storage digambarkan dalam desain: gateway dan Network Server menerjemahkan payload sebelum diteruskan ke ingest. Jalur ini belum dibangun.
