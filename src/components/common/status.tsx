import { cn } from "@/lib/utils";
import type { ValidationStatus } from "@/data/mock";

const statusMeta: Record<
  ValidationStatus,
  { label: string; className: string; dot: string }
> = {
  valid: {
    label: "Valid",
    className: "border-[color-mix(in_oklab,var(--success)_35%,transparent)] text-success bg-[color-mix(in_oklab,var(--success)_12%,transparent)]",
    dot: "bg-success",
  },
  warning: {
    label: "Warning",
    className: "border-[color-mix(in_oklab,var(--warning)_35%,transparent)] text-warning bg-[color-mix(in_oklab,var(--warning)_12%,transparent)]",
    dot: "bg-warning",
  },
  needs_review: {
    label: "Needs Review",
    className: "border-[color-mix(in_oklab,var(--info)_35%,transparent)] text-info bg-[color-mix(in_oklab,var(--info)_12%,transparent)]",
    dot: "bg-info",
  },
  invalid: {
    label: "Invalid",
    className: "border-[color-mix(in_oklab,var(--danger)_38%,transparent)] text-danger bg-[color-mix(in_oklab,var(--danger)_12%,transparent)]",
    dot: "bg-danger",
  },
};

export function StatusBadge({
  status,
  className,
  compact = false,
}: {
  status: ValidationStatus;
  className?: string;
  compact?: boolean;
}) {
  const meta = statusMeta[status];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[10px] font-medium uppercase tracking-[0.1em] transition-colors",
        meta.className,
        className,
      )}
    >
      <span className={cn("h-1.5 w-1.5 rounded-full", meta.dot)} />
      {!compact && meta.label}
    </span>
  );
}

export function ConfidenceMeter({
  value,
  showLabel = true,
  className,
}: {
  value: number;
  showLabel?: boolean;
  className?: string;
}) {
  const pct = Math.round(value * 100);
  const tone = pct >= 90 ? "var(--success)" : pct >= 75 ? "var(--warning)" : "var(--danger)";
  return (
    <div className={cn("flex items-center gap-2", className)}>
      <div className="h-1.5 w-16 overflow-hidden rounded-full bg-muted">
        <div
          className="h-full rounded-full transition-[width] duration-700 ease-out"
          style={{ width: `${pct}%`, background: tone }}
        />
      </div>
      {showLabel && (
        <span className="font-mono text-xs tabular-nums text-muted-foreground">{pct}%</span>
      )}
    </div>
  );
}

export function Delta({ value, positive }: { value: string; positive: boolean }) {
  return (
    <span
      className={cn(
        "font-mono text-xs tabular-nums",
        positive ? "text-success" : "text-danger",
      )}
    >
      {value}
    </span>
  );
}
