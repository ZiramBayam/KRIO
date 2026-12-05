---
title: API
---

# API

[← Dokumentasi]({{ '/dokumentasi/' | relative_url }})

Backend berupa FastAPI. Dokumentasi interaktif tersedia di `/docs` pada server yang berjalan, dan kontrak lengkapnya ada di [`docs/openapi.yaml`]({{ '/docs/openapi.yaml' | relative_url }}). Semua endpoint berada di bawah `/api`.

## Autentikasi

Ada dua jenis kredensial:

| Pemakai | Mekanisme |
|---|---|
| Dasbor dan klien API | `POST /api/auth/login` mengembalikan `access_token` dan `user`. Kirim `Authorization: Bearer <token>`. Token berlaku 30 menit |
| Perangkat dan emulator | Header `X-Device-Key` pada `/api/ingest`, berupa kunci turunan per perangkat dari `KRIO_DEVICE_SECRET` |
| Sopir | Tautan sekali pakai `/api/public/photo-links/{token}`, tanpa login |

Endpoint browser memakai UUID `id` perangkat. Kode seperti `KRIO-0001` hanya dipakai emulator di payload telemetri.

## Kelompok endpoint

| Kelompok | Endpoint |
|---|---|
| Kesehatan | `GET /api/health` |
| Autentikasi | `POST /api/auth/login`, `/api/auth/register`, `/api/auth/logout`, `GET /api/auth/me` |
| Pengguna | `/api/users`, `/api/users/{user_id}`, `/api/users/{user_id}/password` |
| Perangkat | `/api/devices`, `/api/devices/{device_id}`, `/track`, `/key`, `/packet-loss` |
| Produk | `/api/products`, `/api/products/{product_id}` |
| Telemetri | `POST /api/ingest`, `GET /api/readings` |
| Alert | `GET /api/alerts`, `POST /api/alerts/{alert_id}/ack` |
| Pengiriman | `/api/shipments`, `/api/shipments/{id}`, `/readings`, `/shelf-life`, `/forecast`, `/complete`, `/abort`, `/report` |
| Prakiraan | `GET /api/forecasts` |
| Kualitas visual | `/api/shipments/{id}/quality-checks`, `.../photo`, `/photo-links`, `/api/public/photo-links/{token}`, `.../upload` |
| Geocoding | `/api/geocode/search`, `/api/geocode/reverse` |
| Simulasi | `POST /api/simulation`, `POST /api/simulation/stop` |

## Contoh

Masuk dan ambil perangkat:

```bash
TOKEN=$(curl -s http://127.0.0.1:8000/api/auth/login \
  -H 'Content-Type: application/json' \
  -d '{"email":"admin@demo.com","password":"password123"}' | python3 -c 'import sys,json; print(json.load(sys.stdin)["access_token"])')

curl -s http://127.0.0.1:8000/api/devices -H "Authorization: Bearer $TOKEN"
```

Daftar alert aktif, lalu tandai ditangani:

```bash
curl -s 'http://127.0.0.1:8000/api/alerts?status=active' -H "Authorization: Bearer $TOKEN"
curl -s -X POST http://127.0.0.1:8000/api/alerts/<alert_id>/ack -H "Authorization: Bearer $TOKEN"
```

Pembacaan suhu per bucket (`from` dan `to` berformat ISO 8601 dengan zona waktu, bucket `1m`, `5m`, atau `1h`):

```bash
curl -s "http://127.0.0.1:8000/api/readings?device_id=<uuid>&from=2026-11-30T00:00:00Z&to=2026-11-30T06:00:00Z&bucket=5m" \
  -H "Authorization: Bearer $TOKEN"
```

Setiap bucket berisi waktu, rata-rata suhu, dan jumlah pembacaan. Nama parameter yang pasti ada di [kontrak OpenAPI]({{ '/docs/openapi.yaml' | relative_url }}).

## Catatan perilaku

- Acknowledge mengisi `acked_by` dan menutup alert dari daftar aktif. Alert offline juga ditutup otomatis saat telemetri kembali masuk.
- Kesalahan memakai format respons seragam (`errors.ErrorResponse`). `GET /api/health` membalas 503 bila basis data tidak terjangkau.
- Origin dasbor harus tercantum di `KRIO_CORS_ORIGINS`.
- Setelah mengubah API, regenerasi `docs/openapi.yaml` (perintahnya ada di halaman [Memulai]({{ '/dokumentasi/memulai' | relative_url }})).
