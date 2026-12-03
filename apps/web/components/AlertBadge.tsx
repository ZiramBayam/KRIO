import { StatusBadge } from "@/components/StatusBadge";
import type { Alert } from "@/lib/api";
import { alertStatus } from "@/lib/format";

/** Kejadian bertingkat info (mis. pintu dibuka) dicatat, bukan dialarmkan. */
export function AlertBadge({ alert }: { alert: Alert }) {
  if (alert.severity === "info") {
    return (
      <span className="status-pill is-info" title="Dicatat sebagai informasi, bukan alarm.">
        <span aria-hidden="true">ⓘ</span>
        <span>Info</span>
      </span>
    );
  }
  return <StatusBadge status={alertStatus(alert)} />;
}
