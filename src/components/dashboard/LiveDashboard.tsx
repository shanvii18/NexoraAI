import { Link } from "@tanstack/react-router";
import { Boxes } from "lucide-react";
import type { ApiStats, ApiStatus } from "@/lib/live-data";

const STATUS_META: { key: ApiStatus; label: string; color: string }[] = [
  { key: "VALID", label: "Valid", color: "var(--success)" },
  { key: "WARNING", label: "Warning", color: "var(--warning)" },
  { key: "NEEDS_REVIEW", label: "Needs review", color: "var(--info)" },
  { key: "INVALID", label: "Invalid / rejected", color: "var(--danger)" },
];

function pct(value: number | null | undefined): string {
  return value == null ? "—" : `${value.toFixed(1)}%`;
}

/**
 * Dashboard built only from GET /api/stats — every number on it is computed
 * by the backend from stored products. No trends are shown because there is
 * no earlier period to compare against.
 */
export function LiveDashboard({ stats }: { stats: ApiStats }) {
  if (stats.total_products === 0) {
    return (
      <div className="panel mt-6 px-6 py-16 text-center">
        <Boxes className="mx-auto h-8 w-8 text-muted-foreground/50" />
        <h2 className="mt-4 text-lg font-semibold">No products processed yet</h2>
        <p className="mt-1.5 text-sm text-muted-foreground">
          Run a catalogue through the pipeline and this dashboard fills with real numbers.
        </p>
        <Link
          to="/ingestion"
          className="mt-5 inline-flex items-center gap-2 rounded-lg px-4 py-2.5 text-sm font-medium text-primary-foreground transition-all hover:glow-ring"
          style={{ background: "var(--gradient-brand)" }}
        >
          Try the sample catalogue
        </Link>
      </div>
    );
  }

  const valid = stats.status_counts.VALID ?? 0;
  const cards = [
    {
      label: "Products processed",
      value: stats.total_products.toLocaleString(),
      hint: `${stats.avg_attributes_per_product ?? 0} attributes per product on average`,
    },
    {
      label: "Commerce ready",
      value: pct((100 * valid) / stats.total_products),
      hint: `${valid.toLocaleString()} records VALID (auto-accepted or approved)`,
    },
    {
      label: "Pending review",
      value: stats.pending_review.toLocaleString(),
      hint: `${pct(stats.review_rate_pct)} of records needed a human at ingest`,
    },
    {
      label: "UOM compliance",
      value: pct(stats.uom_compliance_pct),
      hint: "Measured attributes with a recognised, valid unit",
    },
  ];

  return (
    <>
      <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((m, i) => (
          <article
            key={m.label}
            className="panel relative overflow-hidden p-5 animate-rise"
            style={{ animationDelay: `${i * 60}ms` }}
          >
            <span
              className="absolute inset-x-0 top-0 h-px opacity-60"
              style={{ background: "var(--gradient-brand)" }}
            />
            <p className="mono-label">{m.label}</p>
            <p className="mt-3 font-display text-[32px] font-semibold leading-none tabular-nums">
              {m.value}
            </p>
            <p className="mt-3 border-t border-hairline pt-3 text-xs leading-relaxed text-muted-foreground">
              {m.hint}
            </p>
          </article>
        ))}
      </div>

      <div className="mt-4 grid gap-4 lg:grid-cols-3">
        <section className="panel p-5 lg:col-span-2">
          <h3 className="text-sm font-semibold">Validation status</h3>
          <p className="mt-1 text-xs text-muted-foreground">Current state of every stored record</p>
          <div className="mt-5 flex h-3 overflow-hidden rounded-full bg-muted">
            {STATUS_META.map((s) => {
              const n = stats.status_counts[s.key] ?? 0;
              return n ? (
                <div
                  key={s.key}
                  title={`${s.label}: ${n}`}
                  style={{ width: `${(100 * n) / stats.total_products}%`, background: s.color }}
                />
              ) : null;
            })}
          </div>
          <div className="mt-4 grid gap-2 sm:grid-cols-4">
            {STATUS_META.map((s) => {
              const n = stats.status_counts[s.key] ?? 0;
              return (
                <div key={s.key} className="rounded-lg border border-hairline px-3 py-2">
                  <p className="flex items-center gap-2 text-xs text-muted-foreground">
                    <span className="h-2 w-2 rounded-full" style={{ background: s.color }} />
                    {s.label}
                  </p>
                  <p className="mt-1 font-mono text-sm tabular-nums">
                    {n}{" "}
                    <span className="text-muted-foreground">
                      ({pct((100 * n) / stats.total_products)})
                    </span>
                  </p>
                </div>
              );
            })}
          </div>
        </section>
        <section className="panel p-5">
          <h3 className="text-sm font-semibold">Data quality</h3>
          <p className="mt-1 text-xs text-muted-foreground">Computed from stored records</p>
          <dl className="mt-5 space-y-4">
            {[
              ["Required-field completion", stats.required_field_completion_pct],
              ["UOM compliance", stats.uom_compliance_pct],
              [
                "Avg model confidence",
                stats.avg_confidence == null ? null : stats.avg_confidence * 100,
              ],
            ].map(([label, value]) => (
              <div key={label as string}>
                <div className="flex justify-between text-xs">
                  <dt className="text-muted-foreground">{label}</dt>
                  <dd className="font-mono tabular-nums">{pct(value as number | null)}</dd>
                </div>
                <div className="mt-1.5 h-1.5 overflow-hidden rounded-full bg-muted">
                  <div
                    className="h-full rounded-full"
                    style={{
                      width: `${(value as number | null) ?? 0}%`,
                      background: "var(--gradient-brand)",
                    }}
                  />
                </div>
              </div>
            ))}
          </dl>
        </section>
      </div>

      <section className="panel mt-4 overflow-hidden">
        <div className="flex items-center justify-between border-b border-hairline px-5 py-4">
          <div>
            <h3 className="text-sm font-semibold">Recent pipeline runs</h3>
            <p className="mt-1 text-xs text-muted-foreground">
              Every catalogue uploaded to this workspace
            </p>
          </div>
          <Link
            to="/ingestion"
            className="rounded-lg border border-hairline px-3 py-1.5 text-xs transition-colors hover:border-primary/45"
          >
            New run
          </Link>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-sm">
            <thead>
              <tr className="border-b border-hairline">
                {[
                  "Source file",
                  "Rows",
                  "Succeeded",
                  "Failed",
                  "Needs review",
                  "Duration",
                  "Started",
                ].map((h) => (
                  <th key={h} className="mono-label px-5 py-2.5 text-left font-normal">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {stats.recent_runs.map((r) => (
                <tr
                  key={r.run_id}
                  className="border-b border-hairline/70 last:border-0 hover:bg-accent/40"
                >
                  <td className="px-5 py-3 font-medium">{r.filename}</td>
                  <td className="px-5 py-3 font-mono text-xs tabular-nums">{r.total_rows}</td>
                  <td className="px-5 py-3 font-mono text-xs tabular-nums text-success">
                    {r.succeeded}
                  </td>
                  <td className="px-5 py-3 font-mono text-xs tabular-nums">{r.failed}</td>
                  <td className="px-5 py-3 font-mono text-xs tabular-nums">
                    {(r.status_counts.NEEDS_REVIEW ?? 0) + (r.status_counts.WARNING ?? 0)}
                  </td>
                  <td className="px-5 py-3 font-mono text-xs text-muted-foreground">
                    {r.duration_s == null ? "—" : `${r.duration_s.toFixed(1)} s`}
                  </td>
                  <td className="px-5 py-3 text-xs text-muted-foreground">
                    {new Date(r.started_at).toLocaleString()}
                  </td>
                </tr>
              ))}
              {stats.recent_runs.length === 0 && (
                <tr>
                  <td colSpan={7} className="px-5 py-8 text-center text-xs text-muted-foreground">
                    No runs recorded yet.
                  </td>
                </tr>
              )}
            </tbody>
          </table>
        </div>
      </section>
    </>
  );
}
