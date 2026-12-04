export type AiInfoKind = "forecast" | "shelflife" | "vision";

export type AiCopyEntry = {
  title: string;
  summary: string;
  bullets: readonly string[];
  limits: readonly string[];
  source: string;
};

/**
 * Satu sumber penjelasan transparansi AI untuk panel prediksi suhu,
 * estimasi umur simpan, dan klasifikasi visual kesegaran ikan (PRD §12-13).
 */
export const AI_COPY: Record<AiInfoKind, AiCopyEntry> = {
  forecast: {
    title: "Prediksi suhu",
    summary:
      "Memperkirakan suhu di dalam boks untuk 30 dan 60 menit ke depan dari pembacaan terbaru, agar Anda sempat bertindak sebelum suhu melewati batas aman.",
    bullets: [
      "Model mempelajari pola perubahan suhu dari data pengiriman rantai dingin stroberi nyata. Suhu di dalam boks mengikuti fisika wadah berpendingin dan tidak bergantung pada jenis produk di dalamnya.",
      "Pada data uji (pengiriman ke-6), perkiraan meleset rata-rata sekitar 0,2 °C (MAE 0,17 °C) untuk 30 menit ke depan dan 0,3 °C (MAE 0,30 °C) untuk 60 menit ke depan.",
      "Peringatan dini terbit saat suhu perkiraan melewati batas aman produk, bukan menunggu suhu terukur benar-benar melewatinya.",
      "Bila riwayat data belum mencapai 60 menit, perkiraan sementara menggunakan suhu terakhir yang terbaca.",
    ],
    limits: [
      "Keakuratan melemah saat suhu naik cepat (lonjakan suhu) atau saat tahap pendinginan awal.",
      "Model dilatih pada 6 pengiriman stroberi di Amerika Serikat (dengan 1 pengiriman uji) dan belum diuji langsung pada boks ikan Anda.",
      "Hasil ini adalah perkiraan untuk peringatan dini, bukan jaminan suhu yang pasti terjadi.",
    ],
    source:
      "Dataset publik Strawberry Cold Chain (USF & UF, CC BY 4.0), dengan evaluasi LightGBM pada ml/reports/dataset_a_forecast.md.",
  },
  shelflife: {
    title: "Estimasi sisa umur simpan",
    summary:
      "Memperkirakan sisa umur simpan produk dari akumulasi paparan suhu selama pengiriman menggunakan persamaan Arrhenius dengan parameter literatur ikan segar.",
    bullets: [
      "Memakai parameter literatur ikan segar sebagai bawaan: energi aktivasi Ea 60 kJ/mol dan umur simpan 10 hari (240 jam) pada suhu referensi 0 °C.",
      "Menghitung akumulasi paparan suhu secara terus-menerus karena setiap kenaikan suhu mempercepat penurunan mutu secara eksponensial.",
      "Proyeksi 60 menit ke depan memasukkan hasil prediksi suhu untuk memperkirakan sisa umur simpan satu jam mendatang.",
      "Suhu rata-rata kinetik (MKT) adalah satu suhu tetap yang setara dengan seluruh riwayat suhu pengiriman, dan nilainya selalu sama atau lebih tinggi dari rata-rata suhu biasa.",
      "Parameter kinetika (Ea, suhu referensi, dan umur simpan acuan) dapat diatur per produk di halaman Produk.",
    ],
    limits: [
      "Angka ini adalah estimasi berbasis model, bukan hasil pengukuran mutu laboratorium dan bukan acuan keamanan pangan.",
      "Parameter bawaan diambil dari literatur umum dan belum dikalibrasi terhadap spesies ikan maupun cara penanganan lokal Anda.",
    ],
    source:
      "Persamaan Arrhenius & USP General Chapter 1079.2 (MKT) dengan rentang literatur ikan segar 49 sampai 84 kJ/mol (PRD KRIO §13).",
  },
  vision: {
    title: "Klasifikasi kesegaran dari foto mata",
    summary:
      "Memberikan indikasi awal tingkat kesegaran ikan dari foto close-up mata ikan berdasarkan pola perubahan visual menurut hari penyimpanan pada dataset publik.",
    bullets: [
      "Membaca bagian tengah foto close-up mata dan memberi satu dari dua hasil: Segar atau Tidak segar.",
      "Skor rata-rata kedua kelas (macro-F1) mencapai 0,610 pada uji utama dan 0,682 pada ujian luar.",
      "Bila keyakinan model rendah (di bawah ambang 70%), hasil akan ditandai secara khusus sebagai kurang yakin agar diperiksa ulang secara langsung.",
      "Digunakan sebagai pelengkap catatan suhu pengiriman sebelum dan sesudah distribusi.",
    ],
    limits: [
      "Belum divalidasi dengan uji organoleptik (seperti SNI 2729) maupun foto ponsel dari pengguna KRIO.",
      "Sensitif terhadap pencahayaan, sudut pengambilan, jarak, latar belakang, dan perbedaan kamera ponsel.",
      "Pada pengujian lintas sumber foto publik, model masih dapat melewatkan sebagian ikan tidak segar maupun keliru menilai ikan segar.",
      "Hanya indikasi visual awal, bukan kepastian mutu dan tidak boleh dipakai menentukan keamanan pangan.",
    ],
    source:
      "Dataset publik Freshness of the Fish Eyes (Prasetyo dkk., 2022, CC BY 4.0) dengan uji luar DaFiF (2024) dan MFED (ml/models/cv/final/README.md).",
  },
};
