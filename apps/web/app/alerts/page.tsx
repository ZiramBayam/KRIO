"use client";

import {
  AlertTriangle,
  BatteryWarning,
  Bell,
  Check,
  CheckCheck,
  ChevronDown,
  DoorOpen,
  Radio,
  RefreshCw,
  ShieldCheck,
  Thermometer,
  Timer,
} from "lucide-react";
import { useRef, useState } from "react";
import { AlertBadge } from "@/components/AlertBadge";
import { AppShell } from "@/components/AppShell";
import { SegmentedControl } from "@/components/SegmentedControl";
import { api, session, type Alert, type Device } from "@/lib/api";
import { alertStatus, clockShort, KIND_LABEL, stamp } from "@/lib/format";
import { usePoll } from "@/lib/usePoll";

const STATUS_FILTER = { active: "Aktif", resolved: "Selesai", all: "Semua" } as const;
const SEVERITY_FILTER = { all: "Semua tingkat", critical: "Kritis", warning: "Waspada" } as const;

const STATUS_OPTIONS = (Object.keys(STATUS_FILTER) as (keyof typeof STATUS_FILTER)[]).map((k) => ({
  value: k,
  label: STATUS_FILTER[k],
}));
const SEVERITY_OPTIONS = (Object.keys(SEVERITY_FILTER) as (keyof typeof SEVERITY_FILTER)[]).map((k) => ({
  value: k,
  label: SEVERITY_FILTER[k],
}));

const PREVIEW_CHILDREN = 2;

function AlertKindIcon({ kind }: { kind: string }) {
  const k = kind.toUpperCase();
  if (k === "DEVICE_OFFLINE" || k === "OFFLINE") return <Radio size={16} />;
  if (
    k === "KEGAGALAN_PENDINGIN" ||
    k === "PREDICTED_EXCURSION" ||
    k === "EXCURSION" ||
    k === "FORECAST_BREACH"
  ) {
    return <Thermometer size={16} />;
  }
  if (k === "PINTU_DIBUKA" || k === "DOOR_OPEN") return <DoorOpen size={16} />;
  if (k === "BATTERY_LOW") return <BatteryWarning size={16} />;
  return <Bell size={16} />;
}

/** Strips redundant "<Device Label>: " prefix inside child thread rows for cleaner scanning. */
function cleanHistoryMessage(message: string, deviceLabel: string): string {
  const trimmed = message.trim();
  const prefix = `${deviceLabel}:`;
  if (trimmed.toLowerCase().startsWith(prefix.toLowerCase())) {
    const rest = trimmed.slice(prefix.length).trim();
    if (rest.length > 0) return rest.charAt(0).toUpperCase() + rest.slice(1);
  }
  return trimmed;
}

interface AlertIncidentGroup {
  key: string;
  primary: Alert;
  history: Alert[];
  all: Alert[];
  unresolved: Alert[];
  deviceLabel: string;
  tone: ReturnType<typeof alertStatus>;
}

export default function AlertsPage() {
  const [status, setStatus] = useState<keyof typeof STATUS_FILTER>("active");
  const [severity, setSeverity] = useState<keyof typeof SEVERITY_FILTER>("all");
  const [failure, setFailure] = useState<string | null>(null);
  const [syncing, setSyncing] = useState(false);
  const [expanded, setExpanded] = useState<Record<string, boolean>>({});
  const [busyKey, setBusyKey] = useState<string | null>(null);
  const seen = useRef<Set<string> | null>(null);

  const alerts = usePoll(() => api<Alert[]>(`/alerts?status=${status}`), 10000, [status]);
  const devices = usePoll(() => api<Device[]>("/devices"), 30000);
  const labels = new Map((devices.data ?? []).map((d) => [d.id, d.label]));
  const canAck = session()?.user.role !== "viewer";

  const list = (alerts.data ?? []).filter((a) => severity === "all" || a.severity === severity);

  // Kelompokkan peringatan berulang per perangkat + jenis kejadian (terbaru sebagai induk)
  const groupMap = new Map<string, Alert[]>();
  for (const a of list) {
    const key = `${a.device_id}::${a.kind}`;
    const existing = groupMap.get(key);
    if (existing) existing.push(a);
    else groupMap.set(key, [a]);
  }
  const incidentGroups: AlertIncidentGroup[] = Array.from(groupMap.entries()).map(([key, items]) => {
    const primary = items[0];
    const deviceLabel = labels.get(primary.device_id) ?? "Perangkat";
    return {
      key,
      primary,
      history: items.slice(1),
      all: items,
      unresolved: items.filter((item) => !item.resolved_at),
      deviceLabel,
      tone: alertStatus(primary),
    };
  });

  if (alerts.data) {
    seen.current = new Set(alerts.data.map((a) => a.id));
  }
  const critical = (alerts.data ?? []).filter((a) => a.severity === "critical" && !a.resolved_at).length;

  function manualRefresh() {
    setSyncing(true);
    alerts.refresh();
    devices.refresh();
    window.setTimeout(() => setSyncing(false), 600);
  }

  function toggleGroup(key: string) {
    setExpanded((prev) => ({ ...prev, [key]: !prev[key] }));
  }

  async function acknowledgeItems(targets: Alert[], lockKey: string) {
    if (targets.length === 0) return;
    setFailure(null);
    setBusyKey(lockKey);
    const idSet = new Set(targets.map((t) => t.id));
    const previous = alerts.data;
    const nowIso = new Date().toISOString();
    alerts.setData((rows) =>
      (rows ?? [])
        .filter((a) => status !== "active" || !idSet.has(a.id))
        .map((a) => (idSet.has(a.id) ? { ...a, resolved_at: nowIso } : a)),
    );
    try {
      await Promise.all(targets.map((a) => api(`/alerts/${a.id}/ack`, { method: "POST" })));
      alerts.refresh();
    } catch (err) {
      alerts.setData(previous);
      setFailure(err instanceof Error ? err.message : "Peringatan gagal ditandai.");
    } finally {
      setBusyKey(null);
    }
  }

  return (
    <AppShell>
      <div className="subpage-head">
        <div className="subpage-head-main">
          <h1 className="page-title">Peringatan</h1>
          <p className="page-subtitle">
            Tandai peringatan yang sudah ditangani supaya tim tahu kondisinya sedang diurus.
          </p>
        </div>
        {alerts.updatedAt && (
          <button type="button" className="sync-action" onClick={manualRefresh} aria-label="Segarkan daftar peringatan">
            <span className={`sync-pulse-dot${critical > 0 ? " is-alert" : ""}`} aria-hidden="true" />
            <span>Diperbarui {clockShort(alerts.updatedAt)} WIB</span>
            <RefreshCw size={13} className={syncing ? "spin-once" : undefined} aria-hidden="true" />
          </button>
        )}
      </div>

      <div className="stat-row">
        <div className={`surface-card kpi-stat-card${critical > 0 ? " is-critical" : ""}`}>
          <div className="kpi-stat-head">
            <span className="fact-label">Kritis dan aktif</span>
            <span className={`kpi-stat-icon${critical > 0 ? " is-critical" : " is-safe"}`} aria-hidden="true">
              {critical > 0 ? <AlertTriangle size={15} /> : <ShieldCheck size={15} />}
            </span>
          </div>
          <div className={`kpi-stat-value num${critical > 0 ? " is-critical" : ""}`}>{critical}</div>
          <p className="kpi-stat-desc">
            {critical > 0
              ? "Perlu ditangani segera karena suhu keluar dari batas produk."
              : "Tidak ada kejadian kritis aktif saat ini."}
          </p>
        </div>

        <div className="surface-card kpi-stat-card">
          <div className="kpi-stat-head">
            <span className="fact-label">Ditampilkan</span>
            <span className="kpi-stat-icon" aria-hidden="true">
              <Bell size={15} />
            </span>
          </div>
          <div className="kpi-stat-value num">{list.length}</div>
          <p className="kpi-stat-desc">
            Filter {STATUS_FILTER[status]}, {SEVERITY_FILTER[severity].toLowerCase()}.
          </p>
        </div>

        <div className="surface-card kpi-stat-card">
          <div className="kpi-stat-head">
            <span className="fact-label">Pemeriksaan otomatis</span>
            <span className="kpi-stat-icon" aria-hidden="true">
              <Timer size={15} />
            </span>
          </div>
          <div className="kpi-stat-value num">30 dtk</div>
          <p className="kpi-stat-desc">Server memeriksa suhu dan perangkat diam setiap 30 detik.</p>
        </div>
      </div>

      <section className="surface-card is-stack">
        <div className="alerts-toolbar">
          <div className="alerts-toolbar-filters">
            <SegmentedControl
              options={STATUS_OPTIONS}
              value={status}
              ariaLabel="Status peringatan"
              onChange={setStatus}
            />
            <SegmentedControl
              options={SEVERITY_OPTIONS}
              value={severity}
              ariaLabel="Tingkat peringatan"
              onChange={setSeverity}
            />
          </div>
          <span className="chip num">{list.length} peringatan</span>
        </div>

        {failure && (
          <div className="note-box is-error" role="alert">
            {failure}
          </div>
        )}
        {alerts.error && (
          <div className="note-box is-error" role="alert">
            <div>
              <b>Peringatan belum bisa dimuat</b>
              <span>{alerts.error}</span>
            </div>
          </div>
        )}
        {!alerts.data && !alerts.error && <div className="skeleton-line" />}
        {alerts.data && list.length === 0 && (
          <div className="note-box">
            <div>
              <b>Tidak ada peringatan</b>
              <span>Semua perangkat sedang dalam kondisi yang tidak memicu peringatan.</span>
            </div>
          </div>
        )}

        {incidentGroups.length > 0 && (
          <div className="alert-thread-list">
            {incidentGroups.map((group) => {
              const a = group.primary;
              const hasHistory = group.history.length > 0;
              const needsTruncation = group.history.length > PREVIEW_CHILDREN + 1;
              const isOpen = Boolean(expanded[group.key]);
              const visibleChildren =
                needsTruncation && !isOpen ? group.history.slice(0, PREVIEW_CHILDREN) : group.history;
              const hiddenCount = group.history.length - PREVIEW_CHILDREN;
              const isGroupBusy = busyKey === group.key;

              return (
                <div key={group.key} className="alert-group">
                  {/* Baris Induk (Kejadian Terbaru) */}
                  <div className={`alert-row is-parent${hasHistory ? " has-thread" : ""}`}>
                    <div className="alert-spine-cell" aria-hidden="true">
                      <span className={`tx-icon alert-parent-icon is-${group.tone}`}>
                        <AlertKindIcon kind={a.kind} />
                      </span>
                    </div>

                    <div className="alert-copy">
                      <div className="alert-title-line">
                        <span className="alert-title">
                          {KIND_LABEL[a.kind] ?? a.kind} di {group.deviceLabel}
                        </span>
                        <AlertBadge alert={a} />
                        {hasHistory && (
                          <span className={`chip alert-count-chip is-${group.tone} num`}>
                            {group.all.length} kejadian
                          </span>
                        )}
                      </div>
                      <p className="alert-msg">{a.message}</p>
                    </div>

                    <span className="alert-time num">{stamp(a.raised_at)}</span>

                    <div className="alert-action">
                      {group.unresolved.length === 0 ? (
                        <span className="chip">
                          <Check size={13} />
                          <span>{a.acked_by ? "Sudah ditangani" : "Pulih otomatis"}</span>
                        </span>
                      ) : group.unresolved.length > 1 ? (
                        <button
                          type="button"
                          className="btn-ghost is-sm"
                          onClick={() => acknowledgeItems(group.unresolved, group.key)}
                          disabled={!canAck || isGroupBusy}
                          title={canAck ? undefined : "Akun hanya lihat tidak bisa menandai peringatan"}
                        >
                          <CheckCheck size={14} />
                          <span>Tangani semua ({group.unresolved.length})</span>
                        </button>
                      ) : (
                        <button
                          type="button"
                          className="btn-ghost is-sm"
                          onClick={() => acknowledgeItems(group.unresolved, a.id)}
                          disabled={!canAck || busyKey === a.id}
                          title={canAck ? undefined : "Akun hanya lihat tidak bisa menandai peringatan"}
                        >
                          <Check size={14} />
                          <span>Tandai ditangani</span>
                        </button>
                      )}
                    </div>
                  </div>

                  {/* Baris Anak Beruntai di Bawah Poros Ikon yang Sama */}
                  {visibleChildren.map((child, idx) => {
                    const isLastNode = !needsTruncation && idx === visibleChildren.length - 1;
                    return (
                      <div
                        key={child.id}
                        className={`alert-row is-child${isLastNode ? " is-last-node" : ""}`}
                      >
                        <div className="alert-spine-cell" aria-hidden="true">
                          <span className={`alert-thread-dot is-${group.tone}`} />
                        </div>

                        <div className="alert-child-copy">
                          <span className="alert-child-seq num">#{idx + 2}</span>
                          <span className="alert-child-msg">
                            {cleanHistoryMessage(child.message, group.deviceLabel)}
                          </span>
                        </div>

                        <span className="alert-time is-child num">{stamp(child.raised_at)}</span>

                        <div className="alert-action">
                          {child.resolved_at ? (
                            <span className="alert-child-done">
                              <Check size={12} aria-hidden="true" />
                              <span>{child.acked_by ? "Ditangani" : "Pulih"}</span>
                            </span>
                          ) : (
                            <button
                              type="button"
                              className="alert-child-ack"
                              onClick={() => acknowledgeItems([child], child.id)}
                              disabled={!canAck || busyKey === child.id}
                              title={canAck ? undefined : "Akun hanya lihat tidak bisa menandai peringatan"}
                            >
                              Tangani
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })}

                  {/* Tombol Ringkas untuk Membuka / Menutup Sisa Riwayat */}
                  {needsTruncation && (
                    <div className="alert-row is-branch-toggle is-last-node">
                      <div className="alert-spine-cell" aria-hidden="true">
                        <span className="alert-thread-dot is-more" />
                      </div>
                      <div className="alert-branch-cell">
                        <button
                          type="button"
                          className={`alert-more-btn${isOpen ? " is-open" : ""}`}
                          aria-expanded={isOpen}
                          onClick={() => toggleGroup(group.key)}
                        >
                          <span>
                            {isOpen
                              ? `Sembunyikan ${hiddenCount} kejadian sebelumnya`
                              : `Tampilkan ${hiddenCount} kejadian sebelumnya`}
                          </span>
                          <ChevronDown size={13} className="alert-more-chev" aria-hidden="true" />
                        </button>
                      </div>
                    </div>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>
    </AppShell>
  );
}
