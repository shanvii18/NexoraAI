import { createFileRoute } from "@tanstack/react-router";
import { Target, Gauge, FlaskConical } from "lucide-react";
import { AppShell, PageHeader } from "@/components/layout/AppShell";
import { AccuracyChart, LatencyChart, Legend } from "@/components/charts/Charts";
import { evaluationMetrics, fieldBreakdown, evaluationDataset } from "@/data/mock";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/evaluation")({
  head: () => ({
    meta: [
      { title: "Model Evaluation — NEXORA" },
      {
        name: "description",
        content:
          "Engineering-grade evaluation of extraction precision, recall, normalization quality, latency and field-level validation outcomes.",
      },
      { property: "og:title", content: "Model Evaluation — NEXORA" },
      {
        property: "og:description",
        content:
          "Precision, recall, latency and field-level quality for the NEXORA enrichment engine.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: EvaluationPage,
});

function EvaluationPage() {
  return (
    <AppShell>
      <PageHeader
        sampleData
        eyebrow="Quality / Evaluation"
        title="Model Evaluation"
        description="Benchmark run v1.0 against the curated industrial gold set. All figures computed on held-out products."
        actions={
          <span className="mono-label rounded-lg border border-hairline bg-surface px-3 py-2">
            RUN v1.0 · 2026-08-21
          </span>
        }
      />

      <section className="grid gap-3 sm:grid-cols-3">
        {evaluationDataset.map((d) => (
          <div key={d.label} className="panel p-5">
            <p className="mono-label">{d.label}</p>
            <p className="mt-2 font-mono text-2xl">{d.value}</p>
          </div>
        ))}
      </section>

      <section className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
        {evaluationMetrics.map((m) => {
          const pass = m.lowerIsBetter ? m.value <= m.target : m.value >= m.target;
          return (
            <div key={m.label} className="panel p-5">
              <div className="flex items-start justify-between gap-3">
                <p className="text-sm font-medium">{m.label}</p>
                <span
                  className={cn(
                    "mono-label rounded-md px-2 py-1",
                    pass ? "bg-emerald-500/10 text-emerald-400" : "bg-amber-500/10 text-amber-400",
                  )}
                >
                  {m.delta}
                </span>
              </div>
              <p className="mt-3 font-mono text-3xl">{m.value}%</p>
              <div className="mt-3 h-1.5 w-full overflow-hidden rounded-full bg-muted">
                <div
                  className="h-full rounded-full"
                  style={{
                    width: `${Math.min(m.value, 100)}%`,
                    background: "var(--gradient-brand)",
                  }}
                />
              </div>
              <p className="mt-2 font-mono text-[11px] text-muted-foreground">
                target {m.target}% · {pass ? "meets SLO" : "below SLO"}
              </p>
            </div>
          );
        })}
      </section>

      <section className="mt-4 grid gap-3 xl:grid-cols-2">
        <div className="panel p-5">
          <div className="mb-4 flex items-center gap-2">
            <Target className="h-4 w-4 text-muted-foreground" />
            <h2 className="text-sm font-medium">Extraction accuracy by run</h2>
          </div>
          <AccuracyChart />
          <Legend
            items={[
              { label: "Precision", color: "var(--chart-1)" },
              { label: "Recall", color: "var(--chart-2)" },
              { label: "F1", color: "var(--chart-3)" },
            ]}
          />
        </div>
        <div className="panel p-5">
          <div className="mb-4 flex items-center gap-2">
            <Gauge className="h-4 w-4 text-muted-foreground" />
            <h2 className="text-sm font-medium">Stage latency (ms)</h2>
          </div>
          <LatencyChart />
          <Legend
            items={[
              { label: "p50", color: "var(--chart-1)" },
              { label: "p95", color: "var(--chart-2)" },
            ]}
          />
        </div>
      </section>

      <section className="panel mt-4 overflow-hidden">
        <div className="flex items-center gap-2 border-b border-hairline px-5 py-4">
          <FlaskConical className="h-4 w-4 text-muted-foreground" />
          <h2 className="text-sm font-medium">Field-level validation outcomes</h2>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-hairline text-left">
                <th className="mono-label px-5 py-3">Field</th>
                <th className="mono-label px-5 py-3">Checks</th>
                <th className="mono-label px-5 py-3">Pass</th>
                <th className="mono-label px-5 py-3">Review</th>
                <th className="mono-label px-5 py-3">Fail</th>
                <th className="mono-label px-5 py-3 w-[220px]">Distribution</th>
              </tr>
            </thead>
            <tbody>
              {fieldBreakdown.map((f) => (
                <tr key={f.field} className="border-b border-hairline/60 last:border-0">
                  <td className="px-5 py-3.5 font-medium">{f.field}</td>
                  <td className="px-5 py-3.5 font-mono text-muted-foreground">
                    {f.checks.toLocaleString()}
                  </td>
                  <td className="px-5 py-3.5 font-mono text-emerald-400">{f.pass}%</td>
                  <td className="px-5 py-3.5 font-mono text-amber-400">{f.review}%</td>
                  <td className="px-5 py-3.5 font-mono text-rose-400">{f.fail}%</td>
                  <td className="px-5 py-3.5">
                    <div className="flex h-1.5 w-full overflow-hidden rounded-full bg-muted">
                      <div className="h-full bg-emerald-500" style={{ width: `${f.pass}%` }} />
                      <div className="h-full bg-amber-500" style={{ width: `${f.review}%` }} />
                      <div className="h-full bg-rose-500" style={{ width: `${f.fail}%` }} />
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </AppShell>
  );
}
