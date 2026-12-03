# KRIO

**Sistem pemantauan rantai dingin prediktif untuk distributor hasil laut.** KRIO mengumpulkan telemetri suhu, menampilkan kondisi perangkat, dan memberi peringatan saat suhu diperkirakan melewati ambang. Sistem juga mengestimasi sisa umur simpan produk.

- [Halaman proyek dan laporan](https://zirambayam.github.io/KRIO/)
- [Panduan dashboard Next.js](apps/web/README.md) dan [API FastAPI](services/api/README.md)
- [Spesifikasi API](docs/openapi.yaml) dan [panduan demo](docs/demo/runbook.md)

## Menjalankan demo lokal

Siapkan API sesuai [panduan backend](services/api/README.md), lalu jalankan dashboard dari direktori root:

```bash
cd apps/web
npm ci
NEXT_PUBLIC_API_BASE=http://127.0.0.1:8000 npm run dev
```

Buka <http://localhost:3000>. Halaman Simulasi menyediakan skenario emulator yang bisa dijalankan dari browser.

## Tim

Kelompok Manut \
Ketua Kelompok: Ramzi Alfito Rizky – 24/540550/TK/60008 \
Anggota 1: Dien Muhammad Scientivan Kurniapramono - 24/533571/TK/59114 \
Anggota 2: Yohanes Anthony Saputra – 24/536237/TK/59524

Departemen Teknologi Elektro dan Teknologi Informasi, Fakultas Teknik, Universitas Gadjah Mada
