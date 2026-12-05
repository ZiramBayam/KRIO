---
title: Memulai
---

# Memulai

[← Dokumentasi]({{ '/dokumentasi/' | relative_url }})

Halaman ini menjalankan KRIO di komputer lokal. Perintah disalin dari panduan di repositori.

## Prasyarat

- Python 3 (pengembangan memakai 3.13)
- Node.js dan npm
- PostgreSQL yang sedang berjalan, dengan akun shell yang boleh membuat database

Ambil kodenya terlebih dahulu:

```bash
git clone https://github.com/ZiramBayam/KRIO.git
cd KRIO
```

## 1. Backend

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

Pertahankan nilai kedua secret saat membuka terminal lain, misalnya dengan menyimpannya di `.env` lalu `set -a; . ./.env; set +a`. Dokumentasi interaktif API ada di `http://127.0.0.1:8000/docs`.

Akun demo lokal:

| Akun | Kata sandi | Akses |
|---|---|---|
| `admin@demo.com` | `password123` | Penuh |
| `viewer@demo.com` | sama | Baca-saja |

Seed ke database remote mewajibkan `KRIO_DEMO_PASSWORD` yang unik.

## 2. Dasbor

```bash
cd apps/web
npm ci
NEXT_PUBLIC_API_BASE=http://127.0.0.1:8000 npm run dev
```

Buka `http://localhost:3000`. Variabel `KRIO_CORS_ORIGINS` di API harus memuat alamat itu (nilai bawaannya sudah `http://localhost:3000`).

## 3. Kirim telemetri

```bash
python -m services.emulator --sink http \
  --endpoint http://127.0.0.1:8000/api/ingest \
  --device-id KRIO-0001 --interval 5 --duration 3m --speed 1 \
  --mode excursion --event-start 10s --setpoint 3.7
```

Perintah ini mengirim satu pembacaan tiap 5 detik. Mode `excursion` menaikkan suhu melewati 4 °C sehingga alert cepat muncul. Seed menempatkan pengiriman aktif pada perangkat `KRIO-0001`, dan pemindai alert berjalan tiap 30 detik. Pada interval normal, perangkat seluler mengirim tiap 5 menit dan LoRa tiap 10 menit.

Cara yang lebih mudah: buka halaman **Simulasi** di dasbor dan jalankan skenario dari browser.

### Mode emulator

| Mode | Perilaku | Menguji |
|---|---|---|
| `normal` | Suhu di sekitar setpoint, di bawah 4 °C | Pemantauan (F1) |
| `excursion` | Kompresor gagal pada `--event-start`; 4 °C naik ke 10 °C dalam sekitar 30 menit | Peringatan dini (F2), `KEGAGALAN_PENDINGIN` |
| `door-open` | Lonjakan sekitar +5 °C tiap 30 menit, lalu pulih | Deteksi anomali (F4), `PINTU_DIBUKA` |
| `offline` | Perangkat berhenti mengirim selama `--offline-duration` | `DEVICE_OFFLINE` |

Opsi lain: `--devices` (daftar `id:link`), `--speed` (0 secepat mungkin, 1 real-time), `--seed` (hasil dapat diulang), `--sink` (`stdout`, `postgres`, `http`), serta `--cellular-loss`, `--lora-loss`, dan `--dead-zone` untuk simulasi jaringan. Daftar lengkap ada di [panduan emulator](https://github.com/ZiramBayam/KRIO/blob/main/services/emulator/README.md).

## Konfigurasi

Salin `.env.example` menjadi `.env`.

| Variabel | Fungsi |
|---|---|
| `DATABASE_URL` | Koneksi PostgreSQL |
| `JWT_SECRET_KEY` | Penanda tangan token (berlaku 30 menit) |
| `KRIO_DEVICE_SECRET` | Rahasia turunan kunci per perangkat untuk header `X-Device-Key` |
| `KRIO_CORS_ORIGINS` | Origin dasbor, dipisah koma |
| `KRIO_DEMO_PASSWORD` | Wajib saat seed ke database remote |
| `KRIO_SMTP_*`, `KRIO_DASHBOARD_URL` | Opsional, email alert |
| `KRIO_DATA_DIR` | Lokasi foto, laporan, dan model |
| `KRIO_FRESHNESS_MODEL` | Opsional, jalur berkas ONNX model kesegaran |
| `NEXT_PUBLIC_API_BASE` | Alamat API untuk dasbor saat pengembangan; kosongkan pada build produksi |
| `NEXT_PUBLIC_DEMO_MODE` | `true` mengisi otomatis email demo di halaman masuk |

Variabel Azure di `.env.example` berasal dari rencana awal dan tidak dipakai demo saat ini. Jangan memasukkan secret asli ke repositori.

## Pengujian

Pakai database kosong yang terpisah. Tes integrasi menolak database yang sudah berisi tenant.

```bash
createdb krio_api_test
export KRIO_TEST_DATABASE_URL=postgresql:///krio_api_test
DATABASE_URL="$KRIO_TEST_DATABASE_URL" python -m alembic -c services/ingest/alembic.ini upgrade head
PYTHONPATH=.:services python -m pytest -q

PYTHONPATH=services python3 -m unittest discover -s services/emulator/tests -v
PYTHONPATH=services python3 -m unittest discover -s services/alerting/tests -v
```

Setelah mengubah API, perbarui kontrak OpenAPI:

```bash
python -c 'from services.api.main import app; import yaml; print(yaml.safe_dump(app.openapi(), sort_keys=False), end="")' > docs/openapi.yaml
```
