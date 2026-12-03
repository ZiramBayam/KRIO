import { STATUS, type Status } from "@/lib/format";

export function StatusBadge({ status }: { status: Status }) {
  const s = STATUS[status];
  return (
    <span className={`status-pill is-${status}`} title={s.hint}>
      <span aria-hidden="true">{s.icon}</span>
      <span>{s.label}</span>
    </span>
  );
}
