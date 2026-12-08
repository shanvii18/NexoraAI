import { createFileRoute, Link } from "@tanstack/react-router";
import { ArrowRight, Sparkles, TrendingDown, TrendingUp, CircleDot, Loader2 } from "lucide-react";
import { AppShell, SampleDataBadge } from "@/components/layout/AppShell";
import {
  ChartFrame,
  VolumeChart,
  ValidationChart,
  CompletenessChart,
  ComplianceChart,
  Legend,
} from "@/components/charts/Charts";
import { dashboardMetrics, enrichmentJobs, validationSplit } from "@/data/mock";
import { cn } from "@/lib/utils";
import { useStats } from "@/lib/live-data";
import { LiveDashboard } from "@/components/dashboard/LiveDashboard";

export const Route = createFileRoute("/")({
  head: () => ({
    meta: [
      { title: "NEXORA Dashboard — Product Intelligence, Automated" },
      {
        name: "description",
        content:
          "Monitor enrichment volume, validation status, attribute completeness and LOV/UOM compliance across your industrial catalogue.",
      },
      { property: "og:title", content: "NEXORA Dashboard — Product Intelligence, Automated" },
      {
        property: "og:description",
        content: "Enterprise dashboard for AI-normalized industrial product data.",
      },
    ],
  }),
  component: Dashboard,
});

const jobStatus = {
  completed:
    "text-success border-[color-mix(in_oklab,var(--success)_35%,transparent)] bg-[color-mix(in_oklab,var(--success)_12%,transparent)]",
  running: "text-primary border-primary/35 bg-primary/10",
  failed:
    "text-danger border-[color-mix(in_oklab,var(--danger)_35%,transparent)] bg-[color-mix(in_oklab,var(--danger)_12%,transparent)]",
};

function Dashboard() {
  const { stats, source, error } = useStats();
  return (
    <AppShell>
      <section className="relative overflow-hidden rounded-2xl border border-hairline bg-surface p-8 lg:p-12 animate-rise">
        <div className="pointer-events-none absolute inset-0 grid-backdrop opacity-70" />
        <div
          className="pointer-events-none absolute -right-24 -top-32 h-72 w-72 rounded-full opacity-25 blur-3xl"
          style={{ background: "var(--gradient-brand)" }}
        />
        <div className="relative max-w-2xl">
          <div className="flex flex-wrap items-center gap-2">
            <span className="inline-flex items-center gap-2 rounded-full border border-hairline bg-surface-raised px-3 py-1 font-mono text-[10px] uppercase tracking-[0.16em] text-muted-foreground">
              <Sparkles className="h-3 w-3 text-primary" />
              Pipeline v1.0
            </span>
            {source === "sample" && <SampleDataBadge />}
          </div>
          <h1 className="mt-5 text-4xl font-semibold leading-[1.08] lg:text-[52px]">
            Product Intelligence, <span className="text-gradient-brand">Automated.</span>
          </h1>
          <p className="mt-4 max-w-xl text-[15px] leading-relaxed text-muted-foreground">
            Transform fragmented industrial product data into trusted, commerce-ready intelligence.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link
              to="/ingestion"
              className="group inline-flex items-center gap-2 rounded-lg px-5 py-2.5 text-sm font-medium text-primary-foreground transition-all duration-300 hover:glow-ring"
              style={{ background: "var(--gradient-brand)" }}
            >
              Enrich Products
              <ArrowRight className="h-4 w-4 transition-transform duration-300 group-hover:translate-x-0.5" />
            </Link>
            <Link
              to="/evaluation"
              className="inline-flex items-center gap-2 rounded-lg border border-hairline bg-surface-raised px-5 py-2.5 text-sm font-medium transition-colors hover:border-primary/45"
            >
              View Evaluation
            </Link>
            <Link
              to="/story"
              className="inline-flex items-center gap-2 rounded-lg border border-hairline bg-surface-raised px-5 py-2.5 text-sm font-medium transition-colors hover:border-primary/45"
            >
              Why NEXORA?
            </Link>
          </div>
        </div>
      </section>

      {source === "live" && stats ? (
        <LiveDashboard stats={stats} />
      ) : source === "loading" ? (
        <div className="flex items-center justify-center gap-2 py-24 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading live metrics…
        </div>
      ) : (
        <>
          {error && (
            <p className="mt-6 text-sm text-destructive">Could not load live metrics: {error}</p>
          )}
          <div className="mt-6 grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
            {dashboardMetrics.map((m, i) => (
              <article
                key={m.label}
                className="panel group relative overflow-hidden p-5 transition-all duration-300 hover:-translate-y-0.5 hover:border-primary/30 animate-rise"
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
                <div className="mt-3 flex items-center gap-2">
                  <span
                    className={cn(
                      "inline-flex items-center gap-1 rounded-md border px-1.5 py-0.5 font-mono text-[11px] tabular-nums",
                      m.trend === "up"
                        ? "border-[color-mix(in_oklab,var(--success)_30%,transparent)] text-success"
                        : "border-[color-mix(in_oklab,var(--warning)_30%,transparent)] text-warning",
                    )}
                  >
                    {m.trend === "up" ? (
                      <TrendingUp className="h-3 w-3" />
                    ) : (
                      <TrendingDown className="h-3 w-3" />
                    )}
                    {m.change}
                  </span>
                  <span className="font-mono text-[10px] text-muted-foreground">
                    vs last quarter
                  </span>
                </div>
                <p className="mt-3 border-t border-hairline pt-3 text-xs leading-relaxed text-muted-foreground">
                  {m.hint}
                </p>
              </article>
            ))}
          </div>

          <div className="mt-6 grid gap-4 lg:grid-cols-3">
            <div className="lg:col-span-2">
              <ChartFrame
                title="Processing volume"
                subtitle="Rows ingested vs successfully enriched, last 7 days"
                height={280}
                action={
                  <Legend
                    items={[
                      { label: "Processed", color: "var(--primary)" },
                      { label: "Enriched", color: "var(--cyan)" },
                    ]}
                  />
                }
              >
                <VolumeChart />
              </ChartFrame>
            </div>
            <ChartFrame
              title="Validation status"
              subtitle="Distribution across the active catalogue"
              height={280}
            >
              <ValidationChart />
            </ChartFrame>
          </div>

          <div className="-mt-2 grid gap-2 sm:grid-cols-4">
            {validationSplit.map((v) => (
              <div
                key={v.key}
                className="flex items-center gap-2 rounded-lg border border-hairline px-3 py-2"
              >
                <CircleDot
                  className="h-3.5 w-3.5"
                  style={{
                    color:
                      v.key === "valid"
                        ? "var(--success)"
                        : v.key === "warning"
                          ? "var(--warning)"
                          : v.key === "needs_review"
                            ? "var(--info)"
                            : "var(--danger)",
                  }}
                />
                <span className="text-xs text-muted-foreground">{v.name}</span>
                <span className="ml-auto font-mono text-xs tabular-nums">{v.value}%</span>
              </div>
            ))}
          </div>

          <div className="mt-4 grid gap-4 lg:grid-cols-2">
            <ChartFrame
              title="Attribute completeness"
              subtitle="Populated required fields by attribute family"
            >
              <CompletenessChart />
            </ChartFrame>
            <ChartFrame
              title="LOV / UOM compliance"
              subtitle="Normalized values inside allowed vocabularies and units"
              action={
                <Legend
                  items={[
                    { label: "LOV", color: "var(--primary)" },
                    { label: "UOM", color: "var(--cyan)" },
                  ]}
                />
              }
            >
              <ComplianceChart />
            </ChartFrame>
          </div>

          <section className="panel mt-4 overflow-hidden">
            <div className="flex items-center justify-between border-b border-hairline px-5 py-4">
              <div>
                <h3 className="text-sm font-semibold">Recent Enrichment Jobs</h3>
                <p className="mt-1 text-xs text-muted-foreground">
                  Latest pipeline runs across connected supplier feeds
                </p>
              </div>
              <Link
                to="/ingestion"
                className="rounded-lg border border-hairline px-3 py-1.5 text-xs transition-colors hover:border-primary/45"
              >
                New job
              </Link>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] text-sm">
                <thead>
                  <tr className="border-b border-hairline">
                    {[
                      "Job",
                      "Source file",
                      "Rows",
                      "Status",
                      "Commerce ready",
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
                  {enrichmentJobs.map((j) => (
                    <tr
                      key={j.id}
                      className="border-b border-hairline/70 transition-colors last:border-0 hover:bg-accent/40"
                    >
                      <td className="px-5 py-3 font-mono text-xs text-muted-foreground">{j.id}</td>
                      <td className="px-5 py-3 font-medium">{j.file}</td>
                      <td className="px-5 py-3 font-mono text-xs tabular-nums">
                        {j.rows.toLocaleString()}
                      </td>
                      <td className="px-5 py-3">
                        <span
                          className={cn(
                            "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.1em]",
                            jobStatus[j.status],
                          )}
                        >
                          {j.status === "running" && (
                            <span className="h-1.5 w-1.5 animate-pulse-dot rounded-full bg-primary" />
                          )}
                          {j.status}
                        </span>
                      </td>
                      <td className="px-5 py-3 font-mono text-xs tabular-nums">{j.ready}</td>
                      <td className="px-5 py-3 font-mono text-xs text-muted-foreground">
                        {j.duration}
                      </td>
                      <td className="px-5 py-3 text-xs text-muted-foreground">{j.started}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </>
      )}
    </AppShell>
  );
}
