# KRIO

**Sistem pemantauan rantai dingin prediktif untuk distributor hasil laut.**

KRIO memberi peringatan *sebelum* ikan rusak, bukan sesudahnya. Sistem membaca suhu boks pendingin secara terus-menerus, memprakirakan suhu 30 dan 60 menit ke depan, menghitung sisa umur simpan produk, dan menandai pintu terbuka atau kegagalan pendingin. Operator juga bisa menambahkan foto mata ikan sebagai bukti visual kesegaran.

Proyek ini dikerjakan untuk mata kuliah Senior Project oleh **Kelompok Manut** (Universitas Gadjah Mada). Segmen yang dituju adalah distributor ikan segar dengan rantai dingin 0–4 °C.

- [Situs proyek dan laporan](https://zirambayam.github.io/KRIO/)
- [PRD v1.2](docs/PRD_KRIO_v1.2.md), sumber acuan untuk fitur, arsitektur, dan model AI
- [Spesifikasi API (OpenAPI)](docs/openapi.yaml)
- [Runbook demo](docs/demo/runbook.md) dan [catatan hosting](docs/demo/hosting.md)

## Daftar isi

- [Masalah yang diselesaikan](#masalah-yang-diselesaikan)
- [Fitur](#fitur)
- [Arsitektur](#arsitektur)
- [Struktur repositori](#struktur-repositori)
- [Memulai secara lokal](#memulai-secara-lokal)
- [Konfigurasi](#konfigurasi)
- [Pengujian](#pengujian)
- [Komponen AI dan hasilnya](#komponen-ai-dan-hasilnya)
- [Pemakaian API](#pemakaian-api)
- [Deployment](#deployment)
- [Batasan yang perlu diketahui](#batasan-yang-perlu-diketahui)
- [Dokumentasi lanjutan](#dokumentasi-lanjutan)
- [Tim](#tim)

## Masalah yang diselesaikan

Umur simpan ikan segar hanya 2–10 hari, dan laju pembusukannya sangat bergantung pada suhu. Distributor kecil umumnya masih memeriksa suhu secara manual, sehingga malam hari dan waktu perjalanan tidak terpantau. Produk korporasi seperti Controlant atau Tive terlalu mahal untuk segmen ini, dan data logger konvensional baru bisa dibaca setelah pengiriman selesai.

KRIO menjawab tiga pertanyaan:

1. Bagaimana memantau rantai dingin terus-menerus, termasuk di wilayah dengan jaringan terbatas?
2. Bagaimana memakai AI untuk memprediksi pelanggaran ambang suhu dan sisa umur simpan sebelum kerusakan terjadi?
3. Bagaimana menyajikannya dalam aplikasi web yang terjangkau dan bisa dipakai tanpa keahlian teknis?

## Fitur

| Kode | Fitur | Ringkasan |
|---|---|---|
| F1 | Pemantauan suhu real-time | Dasbor perangkat, grafik suhu, peta armada, status online/offline |
| F2 | Peringatan dini prediktif | Prakiraan suhu 30 dan 60 menit; alert `PREDICTED_EXCURSION` saat suhu kini aman tetapi diprakirakan keluar rentang |
| F3 | Sisa umur simpan | Model Arrhenius dan Time-Temperature Integration per pengiriman |
| F4 | Deteksi anomali residual | Membedakan `PINTU_DIBUKA` (lonjakan singkat) dari `KEGAGALAN_PENDINGIN` (residual 3σ dan CUSUM) |
| F5 | Laporan compliance | Laporan PDF per pengiriman dengan Mean Kinetic Temperature |
| F6 | Store-and-forward | Telemetri tertunda ditandai `buffered` dan dikirim ulang saat koneksi pulih |
| F7 | Manajemen operasional | Perangkat, produk, pengguna, dan pengiriman, termasuk kunci per perangkat |
| F8 | Kualitas visual ikan | Foto `before` dari dasbor, foto `after` lewat tautan sekali pakai untuk sopir tanpa login; klasifikasi kesegaran mata ikan sebagai indikasi |

Selain itu ada halaman **Simulasi** untuk menjalankan skenario emulator dari browser, dan peringatan email untuk alert tertentu bila SMTP dikonfigurasi.

Peringatan yang diterbitkan:

| Jenis | Pemicu |
|---|---|
| `KEGAGALAN_PENDINGIN` (ambang) | Suhu terukur keluar dari rentang suhu produk. Simpangan sampai 5 °C `warning`, lebih dari itu `critical` |
| `KEGAGALAN_PENDINGIN` (residual) | Residual melewati 3σ, durasi 20 menit atau lebih, dan CUSUM naik |
| `PINTU_DIBUKA` | Lonjakan residual kurang dari 15 menit lalu kembali normal |
| `PREDICTED_EXCURSION` | Prakiraan 30 atau 60 menit keluar dari rentang produk |
| `DEVICE_OFFLINE` | Diam lebih dari 10 menit (seluler) atau 20 menit (LoRa) |

## Arsitektur

```text
Emulator perangkat ──POST /api/ingest (X-Device-Key)──┐
(krio.telemetry.v1)                                   ▼
                                           ┌──────────────────────┐
Browser ──HTTPS──► Caddy ──/api/──────────►│ FastAPI (services/api)│
          │                                │  • auth JWT, CRUD      │
          └─► Dasbor statis (Next.js)      │  • ingest, prakiraan   │
                                           │  • pemindai alert 30 s │
                                           └──────────┬───────────┘
                                                      ▼
                                              PostgreSQL 18
                                  (readings dipartisi per bulan, alembic)
```

Keputusan arsitektur utama (rinciannya di PRD):

- **Konektivitas hybrid.** LoRaWAN untuk titik statis seperti cold storage, seluler untuk boks yang bergerak.
- **Device Emulator adalah komponen tetap.** Payload `krio.telemetry.v1` sama dengan kontrak firmware nyata, jadi perangkat fisik bisa menggantikannya tanpa mengubah backend. Tim tidak memiliki perangkat keras, dan firmware berada di luar scope.
- **Anti-sirkularitas.** Model AI dilatih dan diuji pada dataset publik. Keluaran emulator tidak pernah dipakai sebagai data latih atau uji.
- **Hosting.** Rencana awal memakai layanan terkelola Azure. Demo kini berjalan di satu VPS (PostgreSQL, API, emulator, Caddy). Alasannya ada di [hosting.md](docs/demo/hosting.md).

## Struktur repositori

| Jalur | Isi |
|---|---|
| `apps/web/` | Dasbor Next.js 16 / React 19 (ekspor statis): peta Leaflet, grafik Recharts, tema terang/gelap |
| `services/api/` | Backend FastAPI: autentikasi, perangkat, pembacaan, alert, pengiriman, laporan, foto, simulasi |
| `services/ingest/` | Skema basis data: migrasi Alembic dan SQL awal beserta tesnya |
| `services/alerting/` | Aturan alert: ambang, offline, residual + CUSUM, prakiraan keluar rentang |
| `services/shelflife/` | Kinetika Arrhenius/TTI dan state umur simpan |
| `services/emulator/` | Emulator armada boks pendingin (model termal Newton, mode `normal`, `excursion`, `door-open`, `offline`, simulasi jaringan) |
| `ml/` | Notebook, skrip latih dan evaluasi, laporan, dan artefak model (LightGBM prakiraan, model CV kesegaran) |
| `docs/` | PRD, kontrak OpenAPI, runbook dan bukti demo, laporan |
| `infra/vm/` | Skrip bootstrap, deploy, backup, partisi, dan unit systemd untuk VPS |
| `scripts/` | `seed.py` dan `deploy_db.sh` |
| `design/color-palette/` | Token warna dan palet desain |
| `tests/` | Tes integrasi API demo |
| `firmware/` | Sketsa referensi ESP32 (belum dibangun) |
| `index.md`, `_config.yml` | Situs GitHub Pages proyek (Jekyll) |

## Memulai secara lokal

Prasyarat: Python 3 (pengembangan memakai 3.13), Node.js, dan PostgreSQL yang sedang berjalan dengan akun shell yang boleh membuat database.

### 1. Backend

Dari root repositori:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
createdb krio_dev

export DATABASE_URL=postgresql:///krio_dev
export JWT_SECRET_KEY="$(python -c 'import secrets; print(secrets.token_hex(32))')"
export KRIO_DEVICE_SECRET="$(python -c 'import secrets; print(secrets.token_hex(32))')"

python -m alembic -c services/ingest/alembic.ini upgrade head
python -m scripts.seed
python -m uvicorn services.api.main:app --host 127.0.0.1 --port 8000
```

Pertahankan nilai kedua secret di terminal lain. Dokumentasi interaktif API ada di <http://127.0.0.1:8000/docs>. Akun demo lokal: `admin@demo.com` dengan `password123`, dan `viewer@demo.com` untuk akses baca-saja. Seed ke database remote mewajibkan `KRIO_DEMO_PASSWORD` yang unik.

### 2. Dasbor

```bash
cd apps/web
npm ci
NEXT_PUBLIC_API_BASE=http://127.0.0.1:8000 npm run dev
```

Buka <http://localhost:3000>. `KRIO_CORS_ORIGINS` di API harus memuat alamat tersebut (nilai bawaan sudah `http://localhost:3000`).

### 3. Telemetri

Kirim data dari emulator ke API, lalu lihat hasilnya di dasbor:

```bash
python -m services.emulator --sink http \
  --endpoint http://127.0.0.1:8000/api/ingest \
  --device-id KRIO-0001 --interval 5 --duration 3m --speed 1 \
  --mode excursion --event-start 10s --setpoint 3.7
```

Mode `excursion` membuat suhu naik melewati 4 °C sehingga alert cepat muncul. Seed menempatkan pengiriman aktif pada `KRIO-0001`. Alternatifnya, jalankan skenario dari halaman **Simulasi** di dasbor.

Panduan lengkap per modul: [backend](services/api/README.md), [emulator](services/emulator/README.md), [alerting](services/alerting/README.md), [dasbor](apps/web/README.md).

## Konfigurasi

Salin `.env.example` menjadi `.env` lalu isi nilainya. Variabel yang dipakai demo:

| Variabel | Fungsi |
|---|---|
| `DATABASE_URL` | Koneksi PostgreSQL |
| `JWT_SECRET_KEY` | Penanda tangan token (berlaku 30 menit) |
| `KRIO_DEVICE_SECRET` | Rahasia turunan kunci per perangkat untuk header `X-Device-Key` |
| `KRIO_CORS_ORIGINS` | Daftar origin dasbor, dipisah koma |
| `KRIO_DEMO_PASSWORD` | Wajib saat seed ke database remote |
| `KRIO_SMTP_*`, `KRIO_DASHBOARD_URL` | Opsional, untuk email alert |
| `KRIO_DATA_DIR` | Lokasi foto, laporan, dan model (`$KRIO_DATA_DIR/models/cv-eye-v4.onnx`) |
| `KRIO_FRESHNESS_MODEL` | Opsional, jalur berkas ONNX model kesegaran |
| `NEXT_PUBLIC_API_BASE` | Alamat API untuk dasbor saat pengembangan; kosong pada build produksi |
| `NEXT_PUBLIC_DEMO_MODE` | `true` mengisi otomatis email demo di halaman masuk |

Variabel Azure di `.env.example` (IoT Hub, Blob, ACS, Functions) berasal dari rencana awal dan tidak dipakai demo VPS saat ini. Jangan memasukkan secret asli ke repositori.

## Pengujian

Gunakan database kosong yang terpisah. Tes integrasi menolak database yang sudah berisi tenant.

```bash
# API dan tes integrasi
createdb krio_api_test
export KRIO_TEST_DATABASE_URL=postgresql:///krio_api_test
DATABASE_URL="$KRIO_TEST_DATABASE_URL" python -m alembic -c services/ingest/alembic.ini upgrade head
PYTHONPATH=.:services python -m pytest -q

# Per modul (unittest)
PYTHONPATH=services python3 -m unittest discover -s services/emulator/tests -v
PYTHONPATH=services python3 -m unittest discover -s services/alerting/tests -v
```

Setelah mengubah API, regenerasi kontrak:

```bash
python -c 'from services.api.main import app; import yaml; print(yaml.safe_dump(app.openapi(), sort_keys=False), end="")' > docs/openapi.yaml
```

## Komponen AI dan hasilnya

### Prakiraan suhu

LightGBM, satu model per horizon (30 dan 60 menit), dengan fitur lag, statistik bergerak, laju perubahan, dan jam siklik. Data dibagi per pengiriman, bukan acak per baris, untuk mencegah kebocoran waktu. Model dibandingkan dengan baseline persistence dan Newton cooling. Artefak ada di `ml/models/forecast/`, dan metodenya di PRD §12.2.

### Deteksi anomali

Residual antara suhu terukur dan prakiraan 30 menit sebelumnya dinilai dengan ambang 3σ dan CUSUM. Ambang dikalibrasi pada Dataset B (NAB). Lihat [`ml/reports/anomaly_calibration.md`](ml/reports/anomaly_calibration.md).

### Umur simpan

Laju degradasi `k(T)` mengikuti Arrhenius, dan kerusakan diakumulasi dengan aturan trapesium sampai mencapai 1. Parameter kinetika dibaca dari tabel `products`. Angkanya estimasi dari literatur dan belum dikalibrasi secara lokal.

### Kesegaran ikan (computer vision)

Model `cv-eye-v4`: DINOv2 ViT-B/14 yang dibekukan ditambah regresi logistik, membaca foto close-up satu mata ikan dan mengeluarkan peluang "tidak segar". Dipilih dari sekitar 1.100 kandidat lewat uji pada dataset yang tidak ikut melatihnya. Rincian dan skornya ada di [`ml/models/cv/final/README.md`](ml/models/cv/final/README.md) dan [`ml/reports/cross_dataset/`](ml/reports/cross_dataset/README.md).

### Hasil yang jujur

- Waktu peringatan dini: pada set uji pengiriman 6 Dataset A, model produksi **belum memenuhi** target PRD (≥70% kejadian dengan lead ≥30 menit). Target alarm palsu ≤1 per minggu-perangkat tercapai. Lihat [`ml/reports/lead_time.md`](ml/reports/lead_time.md).
- Model kesegaran: macro-F1 pada dataset yang tidak ikut melatihnya berkisar 0,44–0,68. Hasilnya **indikasi visual, bukan penentu keamanan pangan**, dan antarmuka menyatakannya. Bila berkas model tidak ada atau SHA-256-nya tidak cocok, foto tetap disimpan tanpa klasifikasi.

## Pemakaian API

Spesifikasi lengkap ada di [`docs/openapi.yaml`](docs/openapi.yaml). Kelompok endpoint:

| Kelompok | Contoh |
|---|---|
| Autentikasi dan pengguna | `/api/auth/login`, `/api/auth/me`, `/api/users` |
| Perangkat dan produk | `/api/devices`, `/api/devices/{id}/track`, `/api/products` |
| Telemetri | `/api/ingest` (kunci perangkat), `/api/readings` (bucket `1m`, `5m`, `1h`) |
| Alert | `/api/alerts?status=active`, `/api/alerts/{id}/ack` |
| Pengiriman | `/api/shipments`, `.../readings`, `.../shelf-life`, `.../forecast`, `.../report`, `.../complete` |
| Kualitas visual | `.../quality-checks`, `.../photo-links`, `/api/public/photo-links/{token}` |
| Simulasi | `/api/simulation`, `/api/simulation/stop` |

Catatan penting: endpoint dasbor memakai `Authorization: Bearer <token>` dan UUID `id` perangkat, sedangkan `device_id` seperti `KRIO-0001` hanya dipakai emulator. Parameter waktu `from` dan `to` berformat ISO 8601 dengan zona waktu.

## Deployment

Demo berjalan di satu VPS Ubuntu: PostgreSQL, API dan pemindai alert (`krio-api`), emulator (`krio-emulator`), dasbor statis, dan Caddy dengan HTTPS otomatis. Backup `pg_dump` harian dan partisi `readings` bulanan dijalankan oleh timer systemd. Pemasangan pertama dan deploy ulang memakai `infra/vm/bootstrap.sh` dan `infra/vm/deploy.sh`. Langkahnya ada di [runbook](docs/demo/runbook.md), dan bukti pengujian di [`docs/demo/bukti/`](docs/demo/bukti/README.md).

Dua workflow GitHub Actions tersedia: `main.yml` membangun dan menerbitkan situs proyek ke GitHub Pages, dan `migrate.yml` menjalankan migrasi basis data saat berkas migrasi berubah di `main`.

## Batasan yang perlu diketahui

- Tidak ada perangkat keras. Firmware ESP32 di luar scope, dan `firmware/` hanya berisi sketsa referensi.
- Data demo berasal dari emulator, dan antarmuka menandainya sebagai data demo.
- Target waktu peringatan dini PRD belum tercapai (lihat [hasil](#hasil-yang-jujur)).
- Model kesegaran belum divalidasi dengan uji organoleptik maupun foto pengguna KRIO. Hanya mata ikan yang dinilai, bukan insang atau tekstur daging.
- Parameter umur simpan belum dikalibrasi lokal.
- Antrean store-and-forward emulator berada di memori selama prosesnya berjalan.
- Jalur Azure (IoT Hub, Functions, Blob) tidak diimplementasikan. `infra/` belum berisi provisioning.

## Dokumentasi lanjutan

| Dokumen | Isi |
|---|---|
| [`docs/PRD_KRIO_v1.2.md`](docs/PRD_KRIO_v1.2.md) | Kebutuhan produk, skema data, kontrak perangkat, desain AI, model bisnis |
| [`docs/openapi.yaml`](docs/openapi.yaml) | Kontrak API |
| [`docs/demo/runbook.md`](docs/demo/runbook.md) | Operasional VPS: deploy, cek kondisi, backup dan restore |
| [`docs/demo/hosting.md`](docs/demo/hosting.md) | Alasan dan susunan hosting demo |
| [`services/api/README.md`](services/api/README.md) | Menjalankan dan menguji backend |
| [`services/emulator/README.md`](services/emulator/README.md) | Mode simulasi, model termal, simulasi jaringan |
| [`services/alerting/README.md`](services/alerting/README.md) | Aturan alert dan peredaman |
| [`services/ingest/db/README.md`](services/ingest/db/README.md) | Skema basis data |
| [`apps/web/README.md`](apps/web/README.md) | Dasbor dan variabel lingkungan |
| [`ml/README.md`](ml/README.md) | Laporan dan artefak ML |
| [`design/color-palette/README.md`](design/color-palette/README.md) | Token desain |

## Tim

**Manut Team**

| Nama | NIM | Peran |
|---|---|---|
| Ramzi Alfito Rizky | 24/540550/TK/60008 | Project Manager |
| Dien Muhammad Scientivan Kurniapramono | 24/533571/TK/59114 | UI/UX Designer dan Software Engineer |
| Yohanes Anthony Saputra | 24/536237/TK/59524 | AI Engineer dan Cloud Engineer |

Departemen Teknologi Elektro dan Teknologi Informasi, Fakultas Teknik, Universitas Gadjah Mada.
