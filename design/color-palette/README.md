# Color Palette & Design System KRIO

Token warna, tipografi, gradien status, dan material folder fisik 3D resmi antarmuka KRIO (**Obsidian & Glacier**).

| Berkas | Isi |
|---|---|
| `tokens.css` | Token CSS custom properties lengkap untuk mode utama `data-theme="dark"` (Obsidian) dan `data-theme="light"` (Glacier) |
| `index.html` | Halaman pratinjau interaktif: swatch warna, gradien hero, kertas berkas folder 3D, contoh komponen, dan tabel verifikasi rasio kontras WCAG 2.2 AA langsung dari `tokens.css` |

Buka `index.html` di browser untuk memeriksa seluruh swatch dan rasio kontras.

## Prinsip Design System

- **Mode Utama Gelap Obsidian.** Latar `#080A0F` dengan kartu berlapis `#11151D` dan `#171C27` membuat suhu, status bahaya, dan grafik menonjol tanpa silau pada pemantauan ruang kendali.
- **Aksen Primer Chartreuse & Glacier Mint.** Aksi utama menggunakan `#C6F37F` dengan teks gelap `#0B1804` pada mode gelap (serta `#0B6B5E` di mode terang), dipadukan aksen mint `#68E4D4` untuk indikator koneksi aktif dan fokus keyboard.
- **Tipografi Konsisten.** `Hanken Grotesk` untuk antarmuka dan angka besar (`tabular-nums`), serta `JetBrains Mono` untuk kode perangkat, timestamp teknis, dan indikator numerik tabel.
- **Kontras WCAG 2.2 AA.** Seluruh 29 pasangan warna per mode (58 pasangan total) terverifikasi lulus minimal 4.5:1 untuk teks dan minimal 3:1 untuk komponen UI serta garis grafik.
- **Status tidak dibedakan warna saja.** Badge dan kartu status selalu menyertakan ikon dan label teks: `Aman`, `Waspada`, `Kritis`, `Info`, dan `Offline`.

| Status | Warna Utama (Gelap) | Badge (Latar & Teks) | Arti |
|---|---|---|---|
| Aman | `#89EE9D` | `#C6F37F` & `#0B1804` | Suhu berada di dalam rentang ideal produk |
| Waspada | `#F4C85D` | `#F4C85D` & `#1B1102` | Suhu mendekati batas atau diprediksi melewati ambang |
| Kritis | `#F06C64` | `#D9383E` & `#FFFFFF` | Suhu melewati ambang batas atau pendingin gagal |
| Info | `#79E5D5` | `#79E5D5` & `#051916` | Kejadian tercatat non-alarm atau sinkronisasi data |
| Offline | `#8B96AE` | `#242B3C` & `#D2DCF0` | Perangkat tidak mengirim data melampaui batas waktu |
