# Runbook VPS demo KRIO

Panduan operasional untuk VPS demo. Alasan memakai VPS dan susunan komponennya
ada di [hosting.md](hosting.md).

## Ringkasan

| Hal | Nilai |
|---|---|
| Server | VPS pribadi, Ubuntu 26.04, 2 vCPU, RAM 3,7 GB, disk 38 GB |
| Alamat | `https://<KRIO_HOST>` (dashboard), `https://<KRIO_HOST>/api/health` |
| User aplikasi | `krio`, repository di `/home/krio/KRIO` |
| Secret | `/etc/krio/krio.env` (mode 640, root:krio), tidak pernah di repo |

`KRIO_HOST` adalah subdomain milik tim yang diarahkan ke IP VPS dengan DNS
record A. Nilainya disimpan di `/etc/krio/krio.env`.

VPS ini juga menjalankan aplikasi lain. Jangan mengubah `/etc/caddy/Caddyfile`
selain baris `import /etc/caddy/sites/*.caddy`, dan jangan memakai port
`8000` untuk aplikasi lain.

## Komponen

| Komponen | Cara berjalan |
|---|---|
| PostgreSQL 18 | Service `postgresql`, hanya mendengarkan `127.0.0.1:5432`, database `krio`, role `krio_app` |
| API dan pemindai alert | Service `krio-api` (`infra/vm/krio-api.service`), uvicorn di `127.0.0.1:8000` |
| Emulator perangkat | Service `krio-emulator`, tiga perangkat demo mengirim telemetri real-time ke API |
| Dashboard | Hasil `npm run build` di `/var/www/krio` |
| Caddy | Site `/etc/caddy/sites/krio.caddy` (dari `infra/vm/krio.caddy`), HTTPS otomatis |
| Backup | Timer `krio-backup.timer`, setiap hari 19.00 UTC (02.00 WIB) |
| Partisi readings | Timer `krio-partitions.timer`, setiap tanggal 1 dan saat boot |

Semua service memakai `Restart=always` atau timer `Persistent=true`, sehingga
semuanya hidup lagi sendiri setelah VPS di-restart.

## Pemasangan pertama

Jalankan sekali sebagai user admin yang punya `sudo`:

```sh
curl -fsSL https://raw.githubusercontent.com/ZiramBayam/KRIO/main/infra/vm/bootstrap.sh -o /tmp/krio-bootstrap.sh
sudo bash /tmp/krio-bootstrap.sh main
```

Skrip ini memasang PostgreSQL, membuat user `krio`, membuat database dan secret
acak di `/etc/krio/krio.env`, meng-clone repository, menjalankan `deploy.sh`,
lalu mengisi data seed. Password akun demo dibuat acak dan disimpan sebagai
`KRIO_DEMO_PASSWORD` di file yang sama.

Setelah itu, aktifkan HTTPS:

1. Buat DNS record A dari subdomain ke IP VPS.
2. Isi `KRIO_HOST=<subdomain>` di `/etc/krio/krio.env`.
3. Jalankan deploy (bagian berikut). Caddy mengambil sertifikat sendiri.

## Deploy versi terbaru

```sh
ssh SimpleArt-VPS 'sudo /home/krio/KRIO/infra/vm/deploy.sh main'
```

Skrip ini menarik branch, memasang dependensi, menjalankan migrasi, membangun
dashboard, memasang unit systemd, me-restart API dan emulator, lalu memasang
site Caddy. Konfigurasi Caddy divalidasi lebih dulu. Jika tidak valid, file site
KRIO dihapus dan site lain tidak tersentuh. Argumen pertama bisa diganti nama
branch untuk uji coba.

## Cek kondisi

```sh
systemctl status krio-api krio-emulator --no-pager
sudo journalctl -u krio-api -n 100 --no-pager
systemctl list-timers 'krio-*'
curl -s http://127.0.0.1:8000/api/health
```

## Backup dan restore

Backup tersimpan di `/var/backups/krio`, tujuh salinan terakhir.

```sh
sudo systemctl start krio-backup.service       # backup sekarang
sudo ls -lh /var/backups/krio
```

Restore ke database baru, lalu arahkan API ke sana jika hasilnya benar:

```sh
sudo -u postgres createdb -O krio_app krio_restore
sudo -u krio bash -c 'set -a; . /etc/krio/krio.env; set +a;
  pg_restore --no-owner --dbname="${DATABASE_URL%/krio}/krio_restore" \
  /var/backups/krio/krio-YYYYMMDDTHHMMSSZ.dump'
```

Jangan menyalin isi `/etc/krio/krio.env` ke chat, issue, atau repository.

## Reset data demo sebelum presentasi

Menghapus pembacaan dan alert hasil latihan, lalu mengisi ulang data seed.

```sh
sudo systemctl start krio-backup.service
sudo systemctl stop krio-emulator
sudo -u krio bash -c 'cd ~/KRIO; set -a; . /etc/krio/krio.env; set +a;
  psql "$DATABASE_URL" -c "TRUNCATE alerts, readings; UPDATE devices SET last_seen_at = NULL;";
  .venv/bin/python -m scripts.seed'
sudo systemctl start krio-emulator
```

## Partisi readings

Tabel `readings` dipartisi per bulan. Partisi September 2026 sampai Februari
2027 dibuat oleh migrasi, dan `krio-partitions.timer` membuat partisi bulan
ini dan dua bulan berikutnya. Data di luar rentang masuk `readings_default`.
Partisi baru gagal dibuat jika `readings_default` sudah berisi data untuk
bulan tersebut, jadi timer harus tetap aktif.

## Menghentikan demo

Untuk menghentikan KRIO tanpa mengganggu aplikasi lain di VPS:

```sh
sudo systemctl disable --now krio-emulator krio-api krio-backup.timer krio-partitions.timer
sudo rm /etc/caddy/sites/krio.caddy
sudo caddy validate --config /etc/caddy/Caddyfile --adapter caddyfile && sudo systemctl reload caddy
```

## Model kesegaran ikan (F8)

Klasifikasi foto memakai `cv-eye-v4.onnx` (343 MB). Berkas ini terlalu besar
untuk git, jadi dipasang manual di `/var/lib/krio/models/cv-eye-v4.onnx`.
Sumbernya output kernel Kaggle `anthonysaputra/krio-final-model-v4`.

```sh
sudo install -d -o krio -g krio -m 700 /var/lib/krio/models
sudo install -o krio -g krio -m 600 cv-eye-v4.onnx /var/lib/krio/models/
sudo systemctl restart krio-api
curl -fsS http://127.0.0.1:8000/api/health
sudo journalctl -u krio-api -n 50 --no-pager | grep -i freshness
```

API hanya memakai berkas yang SHA-256-nya sama dengan
`ml/models/cv/metadata.json`. Cek nilai `models.freshness` dari respons
`/api/health`. Nilai `loading` berarti proses memuat model masih berjalan,
`loaded` berarti siap mengklasifikasikan foto, dan `unavailable` berarti foto
tetap disimpan tanpa klasifikasi. Log mencatat alasan ketika model gagal dimuat.
Restart `krio-api` setelah mengganti berkas.

## Laporan, Foto, dan Email

Layanan `krio-api` menyimpan laporan PDF dan foto di `/var/lib/krio`.
Cadangkan direktori ini bersama dump PostgreSQL agar referensi foto dan
laporan tetap bisa dipulihkan. Backup PostgreSQL terjadwal hanya mencakup
database.

Untuk mengaktifkan email, isi `KRIO_SMTP_HOST`, `KRIO_SMTP_FROM`, dan bila
diperlukan `KRIO_SMTP_USERNAME` serta `KRIO_SMTP_PASSWORD` di
`/etc/krio/krio.env`. Port 587 menggunakan STARTTLS. Port 465 menggunakan
TLS langsung. Tetapkan `KRIO_DASHBOARD_URL` ke URL dashboard dan jalankan
`sudo systemctl restart krio-api` setelah konfigurasi berubah.

### Pencarian lokasi pengiriman

Pencarian dan penamaan titik peta memakai layanan publik Nominatim. Isi
`KRIO_GEOCODE_CONTACT` dengan kontak pengelola aplikasi untuk User-Agent.
Kirim hanya nama lokasi umum. Kebijakan layanan membatasi seluruh aplikasi
ke satu permintaan hulu per detik dan mengizinkan pencarian yang dimulai
pengguna lewat tombol cari. Lihat [kebijakan Nominatim](https://operations.osmfoundation.org/policies/nominatim/).

Cache 24 jam dan batas 10 permintaan per pengguna per menit berada di memori
setiap worker. Batas satu permintaan hulu per detik dibagi oleh worker melalui
advisory lock PostgreSQL. Respons 429 berarti pencarian bisa dicoba kembali.
Untuk skala produksi, gunakan geocoder sendiri seperti Photon atau Pelias.
`KRIO_GEOCODE_BASE_URL` memungkinkan penggantian ke instance atau proksi
yang menyediakan kontrak pencarian dan penamaan titik Nominatim.
