---
title: Arsitektur
---

# Arsitektur

[← Dokumentasi]({{ '/dokumentasi/' | relative_url }})

## Gambaran umum

```text
Emulator perangkat ──POST /api/ingest (X-Device-Key)──┐
(krio.telemetry.v1)                                   ▼
                                           ┌───────────────────────┐
Browser ──HTTPS──► Caddy ──/api/──────────►│ FastAPI (services/api) │
          │                                │  • auth JWT, CRUD       │
          └─► Dasbor statis (Next.js)      │  • ingest, prakiraan    │
                                           │  • pemindai alert 30 s  │
                                           └──────────┬────────────┘
                                                      ▼
                                              PostgreSQL 18
                                  (readings dipartisi per bulan, Alembic)
```

| Komponen | Teknologi | Peran |
|---|---|---|
| Dasbor | Next.js 16, React 19, Leaflet, Recharts (ekspor statis) | Pemantauan, grafik, peta armada, alert, pengiriman, simulasi |
| API | FastAPI, uvicorn | Autentikasi, CRUD, ingest telemetri, prakiraan, laporan PDF, foto |
| Alerting | Python, dijalankan oleh API tiap 30 detik | Aturan ambang, offline, residual + CUSUM, prakiraan keluar rentang |
| Umur simpan | Python | Kinetika Arrhenius dan Time-Temperature Integration |
| Emulator | Python | Armada boks pendingin dengan model termal Newton |
| Basis data | PostgreSQL 18, Alembic | Penyimpanan; `readings` dipartisi per bulan |
| Gerbang web | Caddy | HTTPS otomatis, menyajikan dasbor dan meneruskan `/api/` |

## Keputusan arsitektur utama

1. **Konektivitas hybrid, bukan LoRaWAN murni.** LoRaWAN cocok untuk titik statis seperti cold storage, seluler untuk boks yang bergerak. GPS hanya ada di jalur seluler.
2. **Device Emulator adalah komponen tetap.** Tim tidak memiliki perangkat fisik, dan firmware ESP32 berada di luar scope. Kontrak payload emulator identik dengan firmware nyata, sehingga perangkat fisik bisa menggantikannya tanpa mengubah backend.
3. **Model AI dilatih dan diuji pada dataset publik.** Keluaran emulator tidak pernah menjadi data latih atau uji. Emulator hanya menggerakkan demo dan menguji alerting.
4. **Satu VPS menggantikan layanan terkelola Azure.** Rencana awal memakai IoT Hub, Functions, PostgreSQL terkelola, App Service, dan Blob Storage. Karena subscription tidak tersedia, semuanya dipasang sendiri di VPS. Lihat [hosting demo]({{ '/docs/demo/hosting' | relative_url }}).

## Kontrak telemetri `krio.telemetry.v1`

Setiap pembacaan berupa JSON kurang dari 512 byte:

```json
{
  "schema": "krio.telemetry.v1",
  "device_id": "KRIO-0001",
  "ts": "2026-08-28T09:15:00Z",
  "link": "cellular",
  "seq": 10432,
  "temp_c": 2.4,
  "rh_pct": 78.1,
  "batt_v": 3.91,
  "rssi": -87,
  "gps": { "lat": -7.7956, "lon": 110.3695 },
  "buffered": false
}
```

| Field | Wajib | Keterangan |
|---|---|---|
| `schema` | ya | Versi kontrak; backend menolak versi tak dikenal |
| `device_id` | ya | Kode perangkat, misalnya `KRIO-0001` |
| `ts` | ya | Waktu **pengukuran** (ISO 8601 UTC), bukan waktu pengiriman |
| `link` | ya | `lora` atau `cellular` |
| `seq` | ya | Monoton naik per perangkat; dipakai mendeteksi paket hilang |
| `temp_c` | ya | Derajat Celsius |
| `rh_pct`, `batt_v`, `rssi` | tidak | Kelembapan, tegangan baterai, kekuatan sinyal |
| `gps` | tidak | Selalu `null` pada `link: "lora"` |
| `buffered` | ya | `true` untuk hasil sinkronisasi tertunda |

Aturan penting: `ts` menentukan urutan di basis data, jadi data `buffered` disisipkan sesuai waktu ukurnya. Payload yang gagal validasi ditolak dan dicatat tanpa menghentikan pemrosesan pesan lain. Pada jalur LoRa, perangkat mengirim ringkasan rata-rata suhu per jendela 30 menit.

### Waktu offline

Perangkat dianggap offline setelah jeda **lebih dari 10 menit** (seluler) atau **lebih dari 20 menit** (LoRa).

## Skema basis data

Migrasi ada di `services/ingest/alembic/versions/`. Tabel utama:

| Tabel | Isi |
|---|---|
| `tenants`, `users` | Organisasi dan pengguna dengan peran |
| `products` | Produk dengan rentang suhu dan parameter kinetika (`ea_j_per_mol`, `t_ref_k`, `shelf_life_ref_h`) |
| `devices` | Perangkat dan jenis koneksinya |
| `shipments` | Pengiriman dan statusnya |
| `readings` | Pembacaan suhu, dipartisi per bulan |
| `forecasts` | Hasil prakiraan 30 dan 60 menit |
| `alerts` | Peringatan, termasuk `acked_by` dan `resolved_at` |
| `shelf_life_states` | Keadaan umur simpan per pengiriman |
| `reports` | Laporan PDF |
| `shipment_photo_links`, `fish_quality_checks` | Tautan foto sekali pakai dan hasil klasifikasi kesegaran |

Rincian skema ada di [README basis data](https://github.com/ZiramBayam/KRIO/blob/main/services/ingest/db/README.md) dan PRD bagian 10.

## Struktur repositori

| Jalur | Isi |
|---|---|
| `apps/web/` | Dasbor Next.js |
| `services/api/` | Backend FastAPI |
| `services/ingest/` | Migrasi Alembic dan SQL awal |
| `services/alerting/` | Aturan alert |
| `services/shelflife/` | Model umur simpan |
| `services/emulator/` | Emulator perangkat |
| `ml/` | Notebook, skrip, laporan, dan artefak model |
| `docs/` | PRD, OpenAPI, runbook, bukti demo |
| `infra/vm/` | Skrip bootstrap, deploy, backup, partisi, unit systemd |
| `scripts/` | `seed.py`, `deploy_db.sh` |
| `design/color-palette/` | Token warna |
| `firmware/` | Sketsa referensi ESP32 (belum dibangun) |
