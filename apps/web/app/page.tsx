import { ArrowDown, ArrowRight, ArrowUpRight } from "lucide-react";
import type { Metadata } from "next";
import Image from "next/image";
import { BrandMark } from "@/components/BrandMark";
import { ThemeToggle } from "@/components/ThemeToggle";
import { LandingEntry } from "./landing/LandingEntry";
import { LandingExamples, LandingForecast } from "./landing/LandingDemo";
import styles from "./landing/landing.module.css";

export const metadata: Metadata = {
  title: "KRIO | Pemantauan Rantai Dingin Ikan",
  description: "Pantau suhu boks ikan, baca prediksi risiko, dan periksa kondisi ikan dari gudang hingga tujuan.",
};

export default function Home() {
  return (
    <div className={styles.page} id="atas">
      <a className={styles.skip} href="#konten">Lewati ke konten</a>
      <header className={`${styles.siteHeader} ${styles.frame}`}>
        <a className={styles.brand} href="#atas" aria-label="KRIO, beranda">
          <BrandMark size={28} />
          <span>KRIO</span>
        </a>
        <nav className={styles.siteNav} aria-label="Navigasi utama">
          <a href="#tentang">Tentang</a>
          <a href="#simulasi">Prediksi suhu</a>
          <a href="#alur">Pengiriman</a>
          <a href="#fitur">Fitur</a>
          <a href="#faq">FAQ</a>
        </nav>
        <div className={styles.headerActions}>
          <ThemeToggle variant="switch" className={styles.themeToggle} />
          <LandingEntry />
        </div>
      </header>

      <main id="konten" tabIndex={-1}>
        <section className={`${styles.hero} ${styles.frame}`} aria-labelledby="hero-title">
          <div className={styles.heroStage}>
            <Image src="/landing/hero.webp" alt="" width={1774} height={887} preload />
            <div className={styles.heroCopy}>
              <h1 id="hero-title">Pantau suhu boks ikan.<br /> Dari gudang hingga tujuan.</h1>
              <p>Lihat suhu pengiriman dan perkirakan perubahan suhu 30–60 menit ke depan.</p>
              <a className={styles.button} href="#simulasi">
                Coba simulasi suhu
                <ArrowDown size={16} aria-hidden="true" />
              </a>
            </div>
            <a className={styles.heroRoute} href="#alur">
              <span>Gudang</span>
              <ArrowRight size={14} aria-hidden="true" />
              <span>Tujuan</span>
            </a>
          </div>
        </section>

        <section className={`${styles.overview} ${styles.frame}`} id="tentang" aria-labelledby="about-title">
          <div className={styles.aboutRow}>
            <h2 className={styles.sectionLabel} id="about-title">Tentang KRIO</h2>
            <p>KRIO membantu tim distribusi ikan melihat kondisi setiap boks, membaca risiko suhu lebih awal, dan memeriksa ikan saat tiba.</p>
          </div>

          <section className={styles.simulator} id="simulasi" aria-labelledby="simulator-title">
            <h2 id="simulator-title">Simulasi prediksi suhu</h2>
            <LandingForecast />

            <section className={styles.numbers} aria-labelledby="numbers-title">
              <h2 id="numbers-title">Ringkasan pemantauan</h2>
              <dl>
                <div>
                  <dt>Prediksi suhu pertama</dt>
                  <dd>30 <span>menit</span></dd>
                </div>
                <div>
                  <dt>Prediksi suhu lanjutan</dt>
                  <dd>60 <span>menit</span></dd>
                </div>
                <div>
                  <dt>Ambang pada simulasi</dt>
                  <dd>4 <span>°C</span></dd>
                </div>
                <div>
                  <dt>Gudang, perjalanan, tujuan</dt>
                  <dd>3 <span>tahap</span></dd>
                </div>
              </dl>
            </section>
          </section>
        </section>

        <section className={styles.features} id="alur" aria-labelledby="features-title">
          <div className={styles.featureGrid}>
            <div className={styles.featuresIntro}>
              <h2 className={styles.sectionLabel} id="features-title">Alur pengiriman</h2>
              <p>Periksa boks sebelum muat, pantau suhu dalam perjalanan, dan tinjau kondisi ikan saat tiba.</p>
              <a className={`${styles.button} ${styles.buttonSmall}`} href="#simulasi">
                Lihat prediksi
                <ArrowUpRight size={15} aria-hidden="true" />
              </a>
            </div>

            <article id="pengiriman">
              <div className={styles.journeyPhoto} data-theme="dark">
                <Image src="/landing/loading.webp" alt="Ilustrasi pekerja memuat boks ke truk berpendingin" width={1536} height={1024} loading="lazy" />
                <div className={styles.journeyCopy}>
                  <h3>Pantau tiap boks</h3>
                  <p>Lihat suhu, baterai, koneksi, dan peringatan selama pengiriman.</p>
                </div>
              </div>
            </article>

            <article className={styles.qualityArticle} id="mutu">
              <Image src="/landing/fish-on-ice.webp" alt="Ilustrasi ikan segar di atas es dalam boks" width={960} height={640} loading="lazy" />
              <h3>Periksa ikan saat tiba</h3>
              <p>Bandingkan hasil foto mata ikan dan tinjau estimasi sisa umur simpan.</p>
            </article>
          </div>
        </section>

        <section className={`${styles.capabilities} ${styles.frame}`} id="fitur" aria-labelledby="capabilities-title">
          <div className={styles.capabilitiesCopy}>
            <h2 className={styles.sectionLabel} id="capabilities-title">Fitur KRIO</h2>
            <p className={styles.sectionStatement}>Dari data suhu ke tindakan.</p>
            <p>Tiga cara KRIO membantu tim mengikuti kondisi boks dan ikan selama pengiriman.</p>
            <svg className={styles.routeIllustration} viewBox="0 0 230 156" fill="none" aria-hidden="true">
              <path d="M28 121h174M38 121V42l39-20 37 20v79m0-57h48l30 28v29" stroke="currentColor" strokeWidth={3} strokeLinecap="round" strokeLinejoin="round" />
              <path d="M58 120V83h34v37m35-47h28l21 20h-49V73Z" stroke="currentColor" strokeWidth={3} strokeLinejoin="round" />
              <path d="M18 139h197" stroke="currentColor" strokeWidth={2} strokeDasharray="3 7" />
              <circle cx="135" cy="121" r="10" fill="var(--surface-2)" stroke="currentColor" strokeWidth={3} />
              <circle cx="176" cy="121" r="10" fill="var(--surface-2)" stroke="currentColor" strokeWidth={3} />
              <circle cx="76" cy="52" r="5" fill="currentColor" />
            </svg>
          </div>

          <div className={styles.capabilityList}>
            <details className={styles.capability} name="fitur-krio" open>
              <summary>
                <span>Prediksi suhu</span>
                <span className={styles.capabilityTag}>30–60 menit</span>
                <span className={styles.disclosureIcon} aria-hidden="true"></span>
              </summary>
              <div className={styles.capabilityDetail}>
                <p>Bandingkan suhu terukur dengan prediksi 30 dan 60 menit. Jika suhu diperkirakan melewati ambang, tim bisa memeriksa pendingin lebih awal.</p>
                <a className={`${styles.button} ${styles.buttonSmall}`} href="#simulasi">Coba simulasi</a>
              </div>
            </details>
            <details className={styles.capability} name="fitur-krio">
              <summary>
                <span>Pantauan perangkat</span>
                <span className={styles.disclosureIcon} aria-hidden="true"></span>
              </summary>
              <div className={styles.capabilityDetail}>
                <p>Lihat suhu, baterai, dan status koneksi tiap perangkat dari dasbor. Riwayat suhu membantu tim menelusuri kondisi boks sepanjang perjalanan.</p>
                <a className={`${styles.button} ${styles.buttonSmall}`} href="#pengiriman">Lihat alur pengiriman</a>
              </div>
            </details>
            <details className={styles.capability} name="fitur-krio">
              <summary>
                <span>Pemeriksaan kondisi ikan</span>
                <span className={styles.disclosureIcon} aria-hidden="true"></span>
              </summary>
              <div className={styles.capabilityDetail}>
                <p>Bandingkan foto mata ikan sebelum dan sesudah perjalanan. Gunakan juga estimasi sisa umur simpan dari riwayat suhu.</p>
                <a className={`${styles.button} ${styles.buttonSmall}`} href="#mutu">Lihat pemeriksaan ikan</a>
              </div>
            </details>
          </div>
        </section>

        <LandingExamples />

        <section className={`${styles.questions} ${styles.frame}`} id="faq" aria-labelledby="faq-title">
          <div className={styles.questionIntro}>
            <h2 className={styles.sectionLabel} id="faq-title">FAQ</h2>
            <p className={styles.sectionStatement}>Yang sering ditanyakan tentang KRIO.</p>
          </div>

          <div className={styles.questionGrid}>
            <Image src="/landing/faq.webp" width={840} height={1050} alt="Ilustrasi petugas menutup boks ikan berinsulasi sebelum pengiriman" loading="lazy" />
            <div className={styles.faqList}>
              <details className={styles.faqItem} name="faq-krio">
                <summary>Untuk siapa KRIO dibuat?<span className={styles.disclosureIcon} aria-hidden="true"></span></summary>
                <p>KRIO dibuat untuk distributor ikan segar dan hasil laut, serta tim gudang dan penerima yang memantau pengiriman.</p>
              </details>
              <details className={styles.faqItem} name="faq-krio">
                <summary>Seberapa jauh KRIO memprediksi suhu?<span className={styles.disclosureIcon} aria-hidden="true"></span></summary>
                <p>KRIO menampilkan prediksi 30 dan 60 menit ke depan. Hasil prediksi dapat dibandingkan dengan suhu yang terukur dan ambang pengiriman.</p>
              </details>
              <details className={styles.faqItem} name="faq-krio">
                <summary>Apakah 4 °C berlaku untuk semua pengiriman?<span className={styles.disclosureIcon} aria-hidden="true"></span></summary>
                <p>Angka 4 °C pada halaman ini dipakai untuk contoh pengiriman ikan segar. Gunakan ambang yang sesuai dengan produk dan prosedur tim Anda.</p>
              </details>
              <details className={styles.faqItem} name="faq-krio">
                <summary>Kapan foto kondisi ikan diambil?<span className={styles.disclosureIcon} aria-hidden="true"></span></summary>
                <p>Ambil foto mata ikan sebelum pengiriman dan setelah tiba agar hasil pemeriksaan bisa dibandingkan.</p>
              </details>
              <details className={styles.faqItem} name="faq-krio">
                <summary>Apa arti estimasi sisa umur simpan?<span className={styles.disclosureIcon} aria-hidden="true"></span></summary>
                <p>Angka itu adalah perkiraan berbasis model dan riwayat suhu. Tim tetap perlu memeriksa kondisi ikan untuk menilai mutunya.</p>
              </details>
              <details className={styles.faqItem} name="faq-krio">
                <summary>Bisakah saya mencoba simulasi tanpa akun?<span className={styles.disclosureIcon} aria-hidden="true"></span></summary>
                <p>Bisa. Simulasi di halaman ini menggunakan data ilustrasi dan bisa dicoba langsung. Untuk melihat perangkat dan pengiriman Anda, masuk ke KRIO.</p>
              </details>
            </div>
          </div>

          <div className={styles.questionFooter}>
            <p>Ingin melihat cara prediksinya bekerja?</p>
            <a className={`${styles.button} ${styles.buttonSmall}`} href="#simulasi">Coba simulasi</a>
          </div>
        </section>

        <section className={`${styles.closing} ${styles.frame}`} aria-labelledby="closing-title">
          <Image src="/landing/closing.webp" width={1680} height={647} alt="" loading="lazy" />
          <div className={styles.closingCopy}>
            <h2 id="closing-title">Pantau pengiriman berikutnya.</h2>
            <p>Buka dasbor KRIO untuk melihat perangkat, pengiriman, dan peringatan Anda.</p>
            <LandingEntry prominent />
          </div>
        </section>
      </main>

      <footer className={styles.siteFooter} data-theme="dark">
        <div className={`${styles.frame} ${styles.footerTop}`}>
          <div>
            <p>Pemantauan rantai dingin untuk pengiriman ikan.</p>
            <a className={`${styles.button} ${styles.buttonSmall}`} href="#simulasi">Coba simulasi</a>
          </div>
          <nav className={styles.footerChips} aria-label="Jelajahi KRIO">
            <a href="#tentang">Tentang</a>
            <a href="#fitur">Fitur</a>
            <a href="#contoh">Contoh</a>
            <a href="#faq">FAQ</a>
          </nav>
        </div>
        <div className={`${styles.frame} ${styles.footerBottom}`}>
          <a href="#atas" className={styles.footerBrand} aria-label="KRIO, kembali ke atas">KRIO</a>
          <nav className={styles.footerLinks} aria-label="Tautan produk">
            <span>Produk</span>
            <a href="#simulasi">Prediksi suhu</a>
            <a href="#pengiriman">Pengiriman</a>
            <a href="#mutu">Mutu ikan</a>
          </nav>
          <div className={styles.footerIdentity}>
            <span>Proyek</span>
            <p>Kelompok Manut<br />Universitas Gadjah Mada</p>
          </div>
        </div>
        <div className={`${styles.frame} ${styles.footerEnd}`}>
          <span>© KRIO</span>
          <a href="#atas">Kembali ke atas ↑</a>
        </div>
      </footer>
    </div>
  );
}
