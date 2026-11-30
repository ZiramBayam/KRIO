# Bukti demo KRIO di VPS (issue #102)

Diambil pada 30 November 2026 dari https://krio.scientivan.dev, setelah data demo direset dan diisi ulang dengan seed. Tidak ada password atau secret di berkas ini.

| Berkas | Isi | Yang dibuktikan |
|---|---|---|
| `01-health.png` | `GET /api/health` membalas `{"status":"ok"}` | API berjalan dan dapat diakses publik lewat HTTPS |
| `02-login.jpg` | Halaman masuk | Dashboard tersaji dari VPS melalui Caddy |
| `03-database.txt` | Hasil query count PostgreSQL, status service, dan jadwal timer | Migrasi `0001_initial_schema` dan seed berhasil (3 perangkat, 3 pengiriman aktif, 2 produk, ratusan pembacaan), service aktif, backup dan partisi terjadwal |
| `04-dashboard.jpg` | Halaman Pemantauan setelah login | Data emulator real-time terbaca dari database (terakhir terlihat beberapa detik lalu) |
| `05-simulasi-pintu-dibuka.jpg` | Panel Simulasi, skenario pintu dibuka pada Boks A-02 | Alur emulator, ingest, PostgreSQL, scanner alert, dan dashboard tersambung; alert muncul di menit simulasi 11.57 |
| `06-prediksi-suhu.jpg` | Detail Boks A-01 dengan garis dan kartu prediksi | Prediksi 30 dan 60 menit dari model LightGBM tersimpan (#112) dan tampil (#64) |
