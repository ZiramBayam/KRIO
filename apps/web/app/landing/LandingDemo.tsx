"use client";

import { Activity, ArrowLeft, ArrowRight, ArrowUpRight } from "lucide-react";
import Image from "next/image";
import { type CSSProperties, useState } from "react";
import styles from "./landing.module.css";

const scenarios = [
  { id: "normal", label: "Normal", temperatures: [2.8, 2.9] },
  { id: "failure", label: "Pendingin gagal", temperatures: [4.6, 5.7] },
] as const;

const threshold = 4;
const horizons = [30, 60] as const;
const celsius = new Intl.NumberFormat("id-ID", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

export function LandingForecast() {
  const [scenario, setScenario] = useState<(typeof scenarios)[number]>(scenarios[0]);
  const warning = scenario.temperatures.some((value) => value > threshold);

  return (
    <div className={styles.showcase}>
      <section className={`${styles.tile} ${styles.scenariosTile}`} aria-labelledby="scenario-title" data-theme="dark">
        <Activity size={31} aria-hidden="true" />
        <div className={styles.scenarioCopy}>
          <h3 id="scenario-title">Kapan pendingin perlu diperiksa?</h3>
          <p>Pilih kondisi pendingin untuk melihat prediksi suhu Boks A-01.</p>
        </div>
        <fieldset className={styles.scenarioControl}>
          <legend className={styles.visuallyHidden}>Kondisi pendingin</legend>
          {scenarios.map((option) => (
            <label key={option.id}>
              <input
                type="radio"
                name="scenario"
                value={option.id}
                checked={scenario.id === option.id}
                onChange={() => setScenario(option)}
              />
              <span>{option.label}</span>
            </label>
          ))}
        </fieldset>
      </section>

      <a className={`${styles.tile} ${styles.boxTile}`} href="#pengiriman">
        <Image src="/harbor.webp" alt="Boks pendingin biru di dermaga" width={967} height={1450} loading="lazy" />
        <span className={styles.photoLabel}>
          Pantauan pengiriman
          <ArrowUpRight size={15} aria-hidden="true" />
        </span>
      </a>

      <section className={`${styles.tile} ${styles.predictionTile}`} aria-label="Hasil simulasi suhu" aria-live="polite" aria-atomic="true">
        <div>
          <p className={styles.temperature}>2,6 <span>°C</span></p>
          <h3>Suhu terukur</h3>
          <p className={styles.dataNote}>Boks A-01 · Data ilustrasi</p>
        </div>
        <dl className={styles.forecast}>
          {horizons.map((minutes, index) => {
            const temperature = scenario.temperatures[index];
            return (
              <div key={minutes}>
                <dt>+{minutes} menit</dt>
                <dd>
                  <span className={styles.meter} style={{ "--extent": `${temperature / 6 * 100}%` } as CSSProperties} aria-hidden="true" />
                  <span>{celsius.format(temperature)} °C</span>
                </dd>
              </div>
            );
          })}
        </dl>
        <p className={styles.risk} data-level={warning ? "warning" : "safe"}>
          {warning ? `Prediksi melewati ambang ${threshold} °C.` : "Prediksi dalam rentang aman."}
        </p>
      </section>
    </div>
  );
}

const examples = [
  {
    title: "Saat ikan tiba di tujuan",
    description: "Tim penerima membandingkan foto mata ikan sebelum muat dan sesudah tiba. Riwayat suhu membantu tim meninjau kondisi pengiriman.",
    stage: "Penerimaan barang",
    src: "/landing/quality.webp",
    width: 1200,
    height: 800,
    alt: "Ilustrasi petugas memeriksa boks ikan di area penerimaan",
  },
  {
    title: "Saat suhu diperkirakan naik",
    description: "Tim melihat prediksi 30 dan 60 menit dari boks yang masih dalam perjalanan. Jika prediksi melewati ambang, tim dapat memeriksa pendingin.",
    stage: "Selama perjalanan",
    src: "/landing/loading.webp",
    width: 1536,
    height: 1024,
    alt: "Ilustrasi pekerja membawa boks ikan menuju truk berpendingin",
  },
  {
    title: "Sebelum boks dimuat",
    description: "Tim gudang memeriksa suhu awal, baterai, dan koneksi perangkat. Foto mata ikan dicatat sebagai pembanding saat ikan tiba.",
    stage: "Persiapan gudang",
    src: "/harbor.webp",
    width: 967,
    height: 1450,
    alt: "Boks pendingin biru di dermaga",
  },
];

export function LandingExamples() {
  const [index, setIndex] = useState(0);
  const { title, description, stage, ...image } = examples[index];

  function move(step: number) {
    setIndex((current) => (current + step + examples.length) % examples.length);
  }

  return (
    <section className={`${styles.examples} ${styles.frame}`} id="contoh" aria-labelledby="examples-title">
      <div className={styles.exampleContent}>
        <h2 className={styles.sectionLabel} id="examples-title">Contoh penggunaan</h2>
        <article className={styles.exampleStory} aria-live="polite" aria-atomic="true">
          <h3>{title}</h3>
          <p>{description}</p>
        </article>
        <div className={styles.exampleBottom}>
          <p>{stage}</p>
          <div className={styles.exampleControls} role="group" aria-label="Pilih contoh penggunaan">
            <button type="button" className={styles.circleButton} onClick={() => move(-1)} aria-label="Contoh sebelumnya">
              <ArrowLeft size={19} aria-hidden="true" />
            </button>
            <button type="button" className={styles.circleButton} onClick={() => move(1)} aria-label="Contoh berikutnya">
              <ArrowRight size={19} aria-hidden="true" />
            </button>
          </div>
        </div>
      </div>
      <div className={styles.exampleVisual}>
        <p className={styles.exampleCount} aria-hidden="true">
          <span>{String(index + 1).padStart(2, "0")}</span>
          <span>/ {String(examples.length).padStart(2, "0")}</span>
        </p>
        <Image {...image} loading="lazy" />
      </div>
    </section>
  );
}
