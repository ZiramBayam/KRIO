import { StatusBadge } from "@/components/StatusBadge";
import type { Alert } from "@/lib/api";
import { alertStatus } from "@/lib/format";

/** Kejadian bertingkat info (mis. pintu dibuka) dicatat, bukan dialarmkan. */
export function AlertBadge({ alert }: { alert: Alert }) {
  if (alert.severity === "info") {
    return <span className="chip" title="Dicatat sebagai informasi, bukan alarm.">Info</span>;
  }
  return <StatusBadge status={alertStatus(alert)} />;
}
