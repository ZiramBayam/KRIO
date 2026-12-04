"use client";

import { Bell, Check, Clock, ExternalLink, Play, Square, Thermometer } from "lucide-react";
import Link from "next/link";
import { useEffect, useState } from "react";
import { AdminEditor } from "@/components/AdminEditor";
import { AlertBadge } from "@/components/AlertBadge";
import { AppShell } from "@/components/AppShell";
import { StaleBanner } from "@/components/StaleBanner";
import { StatusBadge } from "@/components/StatusBadge";
import { TempChart } from "@/components/TempChart";
import { alertTitle, plainMessage } from "@/lib/alertCopy";
import { api, ApiError, session, type Alert, type Device, type Mode, type Reading, type Shipment, type Simulation } from "@/lib/api";
import { deviceStatus, isActiveShipment, isStale, link, simClock, STATUS, temp } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";

const SCENARIOS: { mode: Mode; name: string; desc: string; shape: string }[] = [
  {
    mode: "normal",
    name: "Operasi normal",
    desc: "Suhu stabil di rentang produk dan data terus masuk.",
    shape: "M3 24 L14 22 L25 25 L36 23 L47 22 L58 24 L65 23",
  },
  {
    mode: "excursion",
    name: "Pendingin gagal",
    desc: "Menit ke-10 pendingin mati, suhu naik melewati batas.",
    shape: "M3 27 L15 27 L24 22 L34 15 L45 10 L56 7 L65 6",
  },
  {
    mode: "door-open",
    name: "Pintu dibuka",
    desc: "Pintu terbuka 5 menit di menit ke-10 dan ke-40, suhu melonjak lalu turun.",
    shape: "M3 26 L14 26 L18 13 L24 25 L38 26 L44 26 L48 13 L54 25 L65 26",
  },
  {
    mode: "offline",
    name: "Perangkat offline",
    desc: "Menit ke-10 sampai 35 perangkat diam, lalu kembali mengirim data.",
    shape: "M3 23 L16 23 M42 23 L65 23",
  },
];

const MODE_NAME = Object.fromEntries(SCENARIOS.map((s) => [s.mode, s.name])) as Record<Mode, string>;

function Preview({ shape, offline, active }: { shape: string; offline?: boolean; active?: boolean }) {
  return (
    <svg width="68" height="36" viewBox="0 0 68 36" className="scenario-svg" aria-hidden="true">
      <line
        x1="0"
        y1="12"
        x2="68"
        y2="12"
        stroke="var(--color-critical)"
        strokeDasharray="3 2"
        strokeWidth="1"
        strokeOpacity="0.72"
      />
      {offline && <rect x="16" y="5" width="26" height="26" rx="3" fill="var(--color-offline-bg)" />}
      <path
        d={shape}
        fill="none"
        stroke={active ? "var(--color-primary)" : "var(--color-accent)"}
        strokeWidth="2.1"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

type SimulationSelection = { device_id: string; mode: Mode };

export default function SimulationPage() {
  const sim = usePoll(() => api<Simulation | null>("/simulation"), 2000);
  const running = sim.data?.state === "running";
  const fast = running ? 3000 : 10000;
  const devices = usePoll(() => api<Device[]>("/devices"), fast, [fast]);
  const [deviceId, setDeviceId] = useState<string | null>(null);
  const [mode, setMode] = useState<Mode>("excursion");
  const [busy, setBusy] = useState(false);
  const [failure, setFailure] = useState<string | null>(null);
  const [confirmRun, setConfirmRun] = useState<SimulationSelection | null>(null);
  const role = session()?.user.role;
  const canRun = role === "owner" || role === "admin";

  useEffect(() => {
    if (sim.data && (running || !deviceId)) setDeviceId(sim.data.device_id);
    else if (!deviceId && devices.data?.length) setDeviceId(devices.data[0].id);
  }, [sim.data, running, deviceId, devices.data]);

  const run = sim.data && sim.data.device_id === deviceId ? sim.data : null;
  const startedAt = run ? new Date(run.started_at).getTime() : null;
  const speed = run?.speed ?? 20;

  const readings = usePoll(
    () => {
      if (!deviceId) return Promise.resolve([] as Reading[]);
      const end = new Date();
      const start = startedAt ? new Date(startedAt - 5000) : new Date(end.getTime() - 3 * 60_000);
      const q = new URLSearchParams({
        device_id: deviceId,
        from: start.toISOString(),
        to: end.toISOString(),
        bucket: "10s",
      });
      return api<Reading[]>(`/readings?${q}`);
    },
    fast,
    [deviceId, startedAt, fast],
  );
  const alerts = usePoll(() => api<Alert[]>("/alerts?status=all"), fast, [fast]);

  const device = devices.data?.find((d) => d.id === deviceId) ?? null;
  const deviceStale = device ? isStale(device) : false;
  const toSim = (iso: string) => (startedAt ? ((new Date(iso).getTime() - startedAt) / 1000) * speed : 0);
  const raw = (readings.data ?? []).map((r) => ({
    x: startedAt ? Math.max(0, toSim(r.ts) / 60) : new Date(r.ts).getTime(),
    temp_c: r.temp_c,
  }));

  const points: { x: number; temp_c: number | null }[] = [];
  const simGaps: Array<[number, number]> = [];
  raw.forEach((p, i) => {
    if (startedAt && i > 0 && p.x - raw[i - 1].x > 5) {
      simGaps.push([raw[i - 1].x, p.x]);
      points.push({ x: (p.x + raw[i - 1].x) / 2, temp_c: null });
    }
    points.push(p);
  });

  const runAlerts = run
    ? (alerts.data ?? []).filter((a) => a.device_id === run.device_id && new Date(a.raised_at).getTime() >= startedAt! - 1000)
    : [];

  const timeline = run
    ? [
        ...(run.events ?? []).map((e) => ({
          key: `e${e.at}${e.text}`,
          sim: e.sim_s,
          text: e.text,
          kind: e.text.includes("berhenti mengirim") ? "offline" : "event",
        })),
        ...runAlerts.map((a) => ({
          key: a.id,
          sim: toSim(a.raised_at),
          text: `${alertTitle(a)}. ${plainMessage(a, { deviceLabel: device?.label })}`,
          kind: "alert",
        })),
        ...runAlerts
          .filter((a) => a.resolved_at)
          .map((a) => ({
            key: `${a.id}-done`,
            sim: toSim(a.resolved_at!),
            kind: "event",
            text: a.acked_by
              ? "Peringatan ditandai sudah ditangani"
              : "Peringatan selesai otomatis karena perangkat kembali mengirim data",
          })),
      ].sort((a, b) => a.sim - b.sim)
    : [];

  const elapsed = run?.sim_elapsed_s ?? 0;
  const duration = run?.duration_s ?? 3600;
  const progressPct = Math.min(100, (elapsed / duration) * 100);
  const activeRunAlerts = runAlerts.filter((a) => !a.resolved_at);

  const pulseDotClass = running
    ? "sync-pulse-dot"
    : run?.state === "failed"
      ? "sync-pulse-dot is-alert"
      : "sync-pulse-dot is-idle";

  async function start(confirmed?: SimulationSelection) {
    if (!deviceId || busy || !canRun) return;
    const selection = confirmed ?? { device_id: deviceId, mode };
    setBusy(true);
    setFailure(null);
    try {
      if (!confirmed) {
        const shipments = await api<Shipment[]>("/shipments");
        if (shipments.some((shipment) => shipment.device_id === selection.device_id && isActiveShipment(shipment))) {
          setConfirmRun(selection);
          return;
        }
      }
      setConfirmRun(null);
      sim.setData(await api<Simulation>("/simulation", {
        method: "POST",
        body: JSON.stringify(selection),
      }));
      void sim.refresh();
    } catch (err) {
      setFailure(err instanceof ApiError && err.status === 409
        ? "Masih ada simulasi berjalan. Tunggu sampai selesai."
        : "Simulasi belum bisa dimulai. Coba lagi sebentar.");
    } finally {
      setBusy(false);
    }
  }

  async function stop() {
    setBusy(true);
    setFailure(null);
    try {
      await api("/simulation/stop", { method: "POST" });
    } catch (err) {
      setFailure(err instanceof Error ? err.message : "Simulasi gagal dihentikan.");
    } finally {
      setBusy(false);
      sim.refresh();
    }
  }

  async function acknowledge(id: string) {
    try {
      await api(`/alerts/${id}/ack`, { method: "POST" });
      alerts.refresh();
    } catch (err) {
      setFailure(err instanceof Error ? err.message : "Peringatan gagal ditandai.");
    }
  }

  return (
    <AppShell>
      <div className="subpage-head">
        <div className="subpage-head-main">
          <h1 className="page-title">Simulasi skenario</h1>
          <p className="page-subtitle">
            Pilih boks dan kejadian, lalu lihat bagaimana KRIO merespons. Satu jam simulasi selesai dalam sekitar 3 menit.
          </p>
          <p className="field-hint">Ini simulasi untuk demo, bukan bukti akurasi model.</p>
        </div>
        <span className="chip">
          <Clock size={14} />
          <span>1 detik nyata sama dengan {speed} detik simulasi</span>
        </span>
      </div>

      {confirmRun && (
        <AdminEditor title="Jalankan simulasi" onClose={() => setConfirmRun(null)}>
          <p>Simulasi akan menambahkan data tiruan ke pengiriman aktif boks ini dan tampil di laporan. Lanjutkan?</p>
          <div className="subpage-actions" style={{ marginTop: 16 }}>
            <button type="button" className="btn-ghost" onClick={() => setConfirmRun(null)}>Batal</button>
            <button type="button" className="btn-pill-primary" disabled={busy} onClick={() => void start(confirmRun)}>
              Lanjutkan
            </button>
          </div>
        </AdminEditor>
      )}

      {failure && (
        <div className="note-box is-error" role="alert">
          <div>
            <b>Ada kendala</b>
            <span>{failure}</span>
          </div>
        </div>
      )}

      <div className="split-layout">
        <section className="surface-card is-stack sim-control-panel">
          <div className="sim-step-block">
            <div className="sim-step-head">
              <div className="sim-step-title">
                <span className="sim-step-num">01</span>
                <h2 className="card-title">Pilih boks pendingin</h2>
              </div>
              <span className="chip num">{(devices.data ?? []).length} unit</span>
            </div>
            <div className="device-pick">
              {(devices.data ?? []).map((d) => {
                const st = deviceStatus(d);
                const selected = d.id === deviceId;
                return (
                  <button
                    key={d.id}
                    type="button"
                    aria-pressed={selected}
                    disabled={running}
                    onClick={() => setDeviceId(d.id)}
                  >
                    <span className="device-pick-top">
                      <span className="device-pick-name">{d.label}</span>
                      <span
                        className={`sim-device-dot is-${st}`}
                        title={STATUS[st].label}
                        aria-label={`Status ${STATUS[st].label}`}
                      />
                    </span>
                    <span className="device-pick-bottom">
                      <span className="device-pick-meta num">
                        {d.device_id}, {link(d.link_type)}
                      </span>
                      <span className="device-pick-temp num">{temp(d.temp_c)}</span>
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="sim-step-divider" />

          <div className="sim-step-block">
            <div className="sim-step-head">
              <div className="sim-step-title">
                <span className="sim-step-num">02</span>
                <h2 className="card-title">Pilih kejadian</h2>
              </div>
            </div>
            <div className="scenario-list">
              {SCENARIOS.map((s) => {
                const selected = mode === s.mode;
                return (
                  <button
                    key={s.mode}
                    type="button"
                    className="scenario"
                    aria-pressed={selected}
                    disabled={running}
                    onClick={() => setMode(s.mode)}
                  >
                    <Preview shape={s.shape} offline={s.mode === "offline"} active={selected} />
                    <span className="scenario-copy">
                      <span className="scenario-name">{s.name}</span>
                      <span className="scenario-desc">{s.desc}</span>
                    </span>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="sim-cta-wrap">
            {running ? (
              <button type="button" className="btn-pill-danger sim-cta-btn" onClick={stop} disabled={busy || !canRun}>
                <Square size={15} />
                <span>Hentikan simulasi</span>
              </button>
            ) : (
              <button
                type="button"
                className="btn-pill-primary sim-cta-btn"
                onClick={() => void start()}
                disabled={busy || !deviceId || !canRun}
              >
                <Play size={15} />
                <span>Jalankan simulasi</span>
              </button>
            )}
            {!canRun && (
              <div className="note-box is-info">
                Akun hanya lihat bisa memantau simulasi tetapi tidak bisa menjalankannya.
              </div>
            )}
          </div>
        </section>

        <div className="sim-stage">
          {device && deviceStale && <StaleBanner device={device} />}

          <section className="surface-card is-stack">
            <div className="card-header" style={{ marginBottom: 0, alignItems: "flex-start" }}>
              <div style={{ minWidth: 0 }}>
                <h2 className="card-title">
                  {run ? `${MODE_NAME[run.mode]} di ${run.device_label}` : "Belum ada simulasi untuk boks ini"}
                </h2>
                <p className="muted" style={{ fontSize: 13, marginTop: 4, lineHeight: 1.45 }}>
                  {run
                    ? {
                        running: "Simulasi sedang berjalan dan data dikirim secara langsung.",
                        finished: "Simulasi selesai. Hasilnya tetap tersimpan di grafik dan daftar peringatan.",
                        stopped: "Simulasi dihentikan sebelum selesai.",
                        failed: `Simulasi gagal. ${run.error ?? ""}`,
                      }[run.state]
                    : "Tekan Jalankan simulasi untuk mulai mengirim data dari boks ini."}
                </p>
              </div>
              {device && <StatusBadge status={deviceStatus(device)} />}
            </div>

            <div className="sim-meter-block">
              <div className="sim-meter-head">
                <div className="sim-meter-clock-group">
                  <div className="sim-clock">{simClock(elapsed)}</div>
                  <div className="muted sim-clock-unit">menit simulasi dari {simClock(duration)}</div>
                </div>
                <span className="chip num">{Math.round(progressPct)}%</span>
              </div>
              <div
                className="progress-bar"
                role="progressbar"
                aria-valuemin={0}
                aria-valuemax={100}
                aria-valuenow={Math.round(progressPct)}
                aria-label="Kemajuan simulasi"
              >
                <span style={{ width: `${progressPct}%` }} />
              </div>
            </div>

            <div className="stat-row">
              <div className="fact-box">
                <div className="fact-label">
                  <Thermometer size={14} />
                  <span>{deviceStale ? "Suhu terakhir" : "Suhu sekarang"}</span>
                  {deviceStale && <span className="chip">Data lama</span>}
                </div>
                <div className={`fact-value num${deviceStale ? " is-stale-temp" : ""}`}>
                  {temp(device?.temp_c ?? null)}
                </div>
              </div>
              <div className="fact-box">
                <div className="fact-label">
                  <span className={pulseDotClass} aria-hidden="true" />
                  <span>Data terkirim</span>
                </div>
                <div className="fact-value num">{run?.sent ?? 0} pesan</div>
              </div>
              <div className="fact-box">
                <div className="fact-label">
                  <Bell size={14} />
                  <span>Peringatan baru</span>
                </div>
                <div className="fact-value num">{runAlerts.length}</div>
              </div>
            </div>
          </section>

          <section className="surface-card is-stack">
            <div className="card-header" style={{ marginBottom: 0, flexWrap: "wrap" }}>
              <div style={{ minWidth: 0 }}>
                <h2 className="card-title">Grafik suhu</h2>
                <p className="muted" style={{ fontSize: 12.5, marginTop: 3 }}>
                  Sumbu bawah memakai menit simulasi, sama dengan jam di atas.
                </p>
              </div>
              {device && (
                <Link className="btn-ghost is-sm" href={`/devices/?id=${device.id}`}>
                  <ExternalLink size={13} />
                  <span>Detail perangkat</span>
                </Link>
              )}
            </div>

            {points.length === 0 ? (
              <div className="note-box">
                <div>
                  <b>Grafik masih kosong</b>
                  <span>Data pertama muncul beberapa detik setelah simulasi berjalan.</span>
                </div>
              </div>
            ) : (
              <TempChart
                points={points}
                min={device?.temp_min_c ?? null}
                max={device?.temp_max_c ?? null}
                gaps={simGaps}
                height={260}
                xLabel="menit simulasi"
                domainX={startedAt ? [0, 60] : undefined}
                formatX={(x) => (startedAt ? `${Math.round(x)} mnt` : new Date(x).toLocaleTimeString("id-ID").slice(0, 5))}
              />
            )}
          </section>

          <section className="surface-card is-stack">
            <div className="card-header" style={{ marginBottom: 0 }}>
              <div style={{ minWidth: 0 }}>
                <h2 className="card-title">Linimasa kejadian</h2>
                <p className="muted" style={{ fontSize: 12.5, marginTop: 3 }}>
                  Kejadian skenario dan respons KRIO diurutkan menurut menit simulasi.
                </p>
              </div>
              {timeline.length > 0 && <span className="chip num">{timeline.length} catatan</span>}
            </div>
            {timeline.length === 0 ? (
              <div className="note-box">
                <div>
                  <b>Belum ada kejadian</b>
                  <span>Linimasa terisi begitu simulasi dimulai.</span>
                </div>
              </div>
            ) : (
              <ol className="timeline">
                {timeline.map((item) => (
                  <li key={item.key}>
                    <span className="t">{simClock(Math.max(0, item.sim))}</span>
                    <span className="dot-col" aria-hidden="true">
                      <span className={`dot ${item.kind}`} />
                    </span>
                    <span className={`timeline-text${item.kind === "alert" ? " is-alert" : ""}`}>{item.text}</span>
                  </li>
                ))}
              </ol>
            )}
          </section>

          {activeRunAlerts.length > 0 && (
            <section className="surface-card is-stack">
              <div className="card-header" style={{ marginBottom: 0 }}>
                <h2 className="card-title">Peringatan yang perlu ditangani</h2>
                <span className="chip num">{activeRunAlerts.length} aktif</span>
              </div>
              <div className="tx-list">
                {activeRunAlerts.map((a) => (
                  <div className="tx-row is-sim-alert" key={a.id}>
                    <div className="tx-alert-badge-col">
                      <AlertBadge alert={a} />
                    </div>
                    <div className="tx-alert-copy">
                      <div className="tx-name">{alertTitle(a)}</div>
                      <div className="tx-sub">{plainMessage(a, { deviceLabel: device?.label })}</div>
                    </div>
                    <div className="tx-alert-action">
                      <button
                        type="button"
                        className="btn-ghost is-sm"
                        onClick={() => acknowledge(a.id)}
                        disabled={!canRun}
                      >
                        <Check size={14} />
                        <span>Tandai ditangani</span>
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      </div>
    </AppShell>
  );
}
