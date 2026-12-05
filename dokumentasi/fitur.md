---
title: Fitur
---

# Fitur

[← Dokumentasi]({{ '/dokumentasi/' | relative_url }})

## Pengguna yang dilayani

| Persona | Peran | Kebutuhan |
|---|---|---|
| Bu Sari | Pelaku bisnis, pengguna utama | Tahu ada masalah selagi masih bisa ditindaklanjuti, dan punya bukti tertulis saat pelanggan komplain |
| Pak Joko | Sopir/kurir | Tidak memakai dasbor. Hanya menerima tautan sekali pakai untuk mengunggah foto saat serah-terima |
| Rina | Admin gudang | Mendaftarkan perangkat, mencatat pengiriman, dan mengunduh laporan |

Peran pengguna di sistem mencakup `owner`, `admin`, dan `viewer`. Akun `viewer` hanya membaca.

## F1. Pemantauan suhu real-time

Dasbor menampilkan kartu perangkat dengan status online/offline, kekuatan sinyal, grafik suhu per rentang waktu (bucket `1m`, `5m`, `1h`), dan peta armada. Banner khusus muncul bila data sudah basi.

## F2. Peringatan dini prediktif

Model LightGBM memprakirakan suhu 30 dan 60 menit ke depan. Bila suhu saat ini masih aman tetapi prakiraan keluar dari rentang produk, sistem menerbitkan alert `PREDICTED_EXCURSION`.

## F3. Sisa umur simpan

Laju degradasi mengikuti persamaan Arrhenius dan kerusakan diakumulasi lewat Time-Temperature Integration. Dasbor menampilkan sisa umur simpan dalam persen dan jam, termasuk proyeksi 60 menit ke depan memakai suhu hasil prakiraan. Angkanya estimasi dari parameter literatur dan belum dikalibrasi secara lokal.

## F4. Deteksi anomali berbasis residual

Residual adalah selisih suhu terukur dengan prakiraan 30 menit sebelumnya. Sistem membedakan dua kejadian:

- **Pintu dibuka**: lonjakan singkat (kurang dari 15 menit) lalu kembali normal, keparahan `info`.
- **Kegagalan pendingin**: residual melewati 3σ selama 20 menit atau lebih dan CUSUM naik, keparahan `critical`.

Rentang 15–20 menit adalah zona abu-abu, dan kejadian tidak diulang dalam satu episode. Jalur residual baru aktif setelah boks pernah mencapai batas suhu produk.

## F5. Laporan compliance

Admin dapat mengunduh PDF per pengiriman berisi grafik suhu, tabel ringkasan, daftar pelanggaran, dan **Mean Kinetic Temperature** (rumus USP General Chapter 1079.2). Laporan memuat identitas perangkat, penanggung jawab, asal, tujuan, dan stempel waktu.

## F6. Store-and-forward

Saat koneksi terputus, perangkat menyimpan pembacaan secara lokal. Setelah pulih, data dikirim dengan `buffered: true` dan disisipkan sesuai `ts`. Nomor `seq` memungkinkan deteksi paket hilang. Pengiriman backlog dibatasi: seluler maksimal 10 pembacaan tertunda per menit simulasi, dan LoRa mengirim ringkasan per jendela 30 menit dengan anggaran airtime yang dapat diatur. Pada emulator, antrean berada di memori selama prosesnya berjalan.

## F7. Manajemen operasional

Halaman perangkat, produk, pengiriman, dan tim. Tiap perangkat memiliki kunci sendiri untuk header `X-Device-Key`. Pengiriman dapat diselesaikan atau dibatalkan, dan checklist onboarding membantu pengguna baru menambahkan perangkat pertama.

## F8. Kualitas visual ikan

1. Foto `before` diunggah dari dasbor lewat kamera ponsel saat pengiriman dimulai.
2. Foto `after` diunggah lewat **tautan sekali pakai** yang dikirim ke sopir. Tautan terikat pada satu pengiriman, tanpa login, dan kedaluwarsa setelah dipakai sekali atau setelah jangka waktu tertentu.
3. Model mengklasifikasikan foto close-up mata ikan sebagai segar atau tidak segar dengan skor keyakinan. Di bawah 0,7 keyakinan, hasil ditandai "kurang yakin".
4. Hasil `before` dan `after` tampil berdampingan di linimasa pengiriman. Bila klasifikasi visual berbeda jauh dari estimasi umur simpan berbasis suhu, dasbor menampilkan catatan diskrepansi dan tidak menimpa salah satunya.

Hasil adalah **indikasi visual**, bukan penentu keamanan pangan, dan antarmuka menyatakannya. Bila berkas model tidak tersedia, foto tetap disimpan tanpa klasifikasi.

## Simulasi

Halaman Simulasi menjalankan skenario emulator (normal, kegagalan pendingin, pintu dibuka, offline, kehilangan paket) dari browser. Data hasil simulasi ditandai sebagai data demo pada grafik dan peringatan.

## Jenis alert

| Jenis | Pemicu | Keparahan |
|---|---|---|
| `KEGAGALAN_PENDINGIN` (ambang) | Suhu terukur keluar dari rentang `temp_min_c`–`temp_max_c` produk | `warning` sampai simpangan 5 °C, lebih dari itu `critical` |
| `KEGAGALAN_PENDINGIN` (residual) | Residual melewati 3σ, 20 menit atau lebih, CUSUM naik | `critical` |
| `PINTU_DIBUKA` | Lonjakan residual kurang dari 15 menit lalu normal | `info` |
| `PREDICTED_EXCURSION` | Prakiraan 30 atau 60 menit keluar dari rentang produk | |
| `DEVICE_OFFLINE` | Diam lebih dari 10 menit (seluler) atau 20 menit (LoRa) | |

**Peredaman.** Maksimal satu alert per perangkat per jenis dalam 30 menit untuk suhu dan 1 jam untuk offline. Alert `DEVICE_OFFLINE` ditutup otomatis (`resolved_at`) begitu perangkat kembali mengirim. Operator dapat menandai alert sebagai ditangani lewat tombol acknowledge, yang mengisi `acked_by` dan menutupnya dari daftar aktif.

Jalur ambang menilai suhu terukur, sedangkan jalur residual membandingkan suhu dengan prakiraan. Keduanya dapat menghasilkan `kind=KEGAGALAN_PENDINGIN`, dengan pesan dan peredaman yang terpisah. Ambang residual ada di `anomaly_config.json`. Alert `warning` dan `critical` juga dikirim lewat email ke pengguna `owner` dan `admin` tenant bila SMTP dikonfigurasi, paling banyak satu email per perangkat per jam.
