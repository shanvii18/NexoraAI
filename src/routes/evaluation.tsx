import { createFileRoute } from "@tanstack/react-router";
import { FlaskConical, ListChecks, Scale, Terminal, TriangleAlert } from "lucide-react";
import { AppShell, PageHeader } from "@/components/layout/AppShell";
import rawMetrics from "../../results/metrics.json";
import { cn } from "@/lib/utils";

/*
 * Every number on this page comes from results/metrics.json, written by
 * eval/run_eval.py (real Gemini calls, hand-labelled gold data). The JSON is
 * bundled at build time, so the page needs no backend.
 */

type Ratio = number | null;

interface AttributeScores {
  gold_attributes: number;
  found_correct: number;
  predicted_scored: number;
  predicted_correct: number;
  unscored_extras: number;
  precision: Ratio;
  recall: Ratio;
  f1: Ratio;
  recall_by_attribute: Record<string, { found: number; total: number; recall: Ratio }>;
  errors: {
    row: number;
    attribute: string;
    expected: string | string[];
    predicted: (string | null)[] | null;
  }[];
}

interface StatusScores {
  accuracy: Ratio;
  rows: number;
  confusion: Record<string, Record<string, number>>;
  review_routing: { should_flag: number; flagged: number; precision: Ratio; recall: Ratio };
  errors: { row: number; expected: string; predicted: string }[];
}

interface DatasetMetrics {
  dataset: string;
  role: string;
  rows_in_file: number;
  rows_labelled: number;
  rows_processed: number;
  rows_failed: number;
  duplicates: { expected: number[]; skipped: number[]; correct: boolean };
  identity: {
    accuracy: Ratio;
    hallucinated: number;
    blank_fields_in_gold: number;
    fields: Record<string, { correct: number; total: number; accuracy: Ratio }>;
    errors: { row: number; field: string; expected: string | null; predicted: string | null }[];
  };
  attributes: { ai_only: AttributeScores; ai_plus_rules: AttributeScores };
  status: StatusScores;
  latency: {
    llm_calls: number;
    p50_s: number | null;
    p95_s: number | null;
    rows_per_min: number | null;
  };
}

interface Overall {
  rows_labelled: number;
  rows_processed: number;
  rows_failed: number;
  duplicates_correct: boolean;
  identity_accuracy: Ratio;
  identity_hallucinated: number;
  identity_hallucinated_by_model: number;
  identity_blank_fields: number;
  attributes_ai_only: { precision: Ratio; recall: Ratio; f1: Ratio; gold_attributes: number };
  attributes_ai_plus_rules: { precision: Ratio; recall: Ratio; f1: Ratio; gold_attributes: number };
  status: { accuracy: Ratio; review_precision: Ratio; review_recall: Ratio };
}

interface EvalMetrics {
  generated_at: string;
  git_commit: string;
  model_chain: string[];
  models_served: Record<string, number>;
  datasets: DatasetMetrics[];
  overall: Overall;
}

const metrics = rawMetrics as unknown as EvalMetrics;

const REPO_URL = "https://github.com/shanvii18/NexoraAI";

export const Route = createFileRoute("/evaluation")({
  head: () => ({
    meta: [
      { title: "Evaluation — NEXORA" },
      {
        name: "description",
        content:
          "Measured accuracy of NEXORA on hand-labelled supplier catalogues: attribute precision and recall, identity accuracy, status accuracy and latency.",
      },
      { property: "og:title", content: "Evaluation — NEXORA" },
      {
        property: "og:description",
        content: "Real, reproducible accuracy numbers for the NEXORA enrichment pipeline.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: EvaluationPage,
});

function pct(value: Ratio): string {
  return value === null ? "—" : `${(value * 100).toFixed(1)}%`;
}

function formatGold(value: string | string[] | null): string {
  if (value === null) return "(blank)";
  return Array.isArray(value) ? value.join(" or ") : value;
}

function EvaluationPage() {
  const o = metrics.overall;
  const runDate = metrics.generated_at.slice(0, 10);
  const models = Object.entries(metrics.models_served)
    .map(([model, n]) => `${model} (${n})`)
    .join(", ");
  const latencies = metrics.datasets.map((d) => d.latency);
  const p50 = Math.max(...latencies.map((l) => l.p50_s ?? 0));

  return (
    <AppShell>
      <PageHeader
        eyebrow="Quality / Evaluation"
        title="Evaluation"
        description={`Measured on ${o.rows_labelled} hand-labelled rows from ${metrics.datasets.length} supplier catalogues (one held out), with real Gemini calls. Nothing on this page is estimated.`}
        actions={
          <span className="mono-label rounded-lg border border-hairline bg-surface px-3 py-2">
            RUN {runDate} · {metrics.git_commit}
          </span>
        }
      />

      <section className="grid gap-3 sm:grid-cols-2 xl:grid-cols-3">
        <Headline
          label="Attribute F1"
          value={pct(o.attributes_ai_plus_rules.f1)}
          detail={`precision ${pct(o.attributes_ai_plus_rules.precision)} · recall ${pct(o.attributes_ai_plus_rules.recall)} over ${o.attributes_ai_plus_rules.gold_attributes} labelled attributes`}
        />
        <Headline
          label="Identity accuracy"
          value={pct(o.identity_accuracy)}
          detail="part number, brand and manufacturer, exact match"
        />
        <Headline
          label="Status accuracy"
          value={pct(o.status.accuracy)}
          detail="VALID / WARNING / NEEDS_REVIEW vs the label"
        />
        <Headline
          label="Problem rows sent to review"
          value={pct(o.status.review_recall)}
          detail={`precision ${pct(o.status.review_precision)} (flags that were real problems)`}
        />
        <Headline
          label="Invented identity values"
          value={`${o.identity_hallucinated_by_model} → ${o.identity_hallucinated}`}
          detail={`of ${o.identity_blank_fields} fields the supplier left blank: made up by the model → left in the final record (the provenance rule removes them)`}
          good={o.identity_hallucinated === 0}
        />
        <Headline
          label="LLM call latency (p50)"
          value={`${p50.toFixed(1)} s`}
          detail="free-tier Gemini, worst catalogue median; varies with quota"
        />
      </section>

      <section className="panel mt-4 p-5">
        <div className="mb-1 flex items-center gap-2">
          <Scale className="h-4 w-4 text-muted-foreground" />
          <h2 className="text-sm font-medium">What the rule engine adds</h2>
        </div>
        <p className="mb-4 text-xs text-muted-foreground">
          Same run, scored twice against values in canonical form (<code>38 lb</code>,{" "}
          <code>120 V</code>): the model's output as written (<em>AI only</em>) and the final record
          after NEXORA's unit normalizer (<em>AI + rules</em>).
        </p>
        <div className="space-y-4">
          <CompareRow
            label="Attribute precision"
            before={o.attributes_ai_only.precision}
            after={o.attributes_ai_plus_rules.precision}
          />
          <CompareRow
            label="Attribute recall"
            before={o.attributes_ai_only.recall}
            after={o.attributes_ai_plus_rules.recall}
          />
          <CompareRow
            label="Attribute F1"
            before={o.attributes_ai_only.f1}
            after={o.attributes_ai_plus_rules.f1}
          />
        </div>
        <div className="mt-4 flex gap-4 font-mono text-[11px] text-muted-foreground">
          <span className="flex items-center gap-1.5">
            <span className="h-2 w-2 rounded-full bg-muted-foreground/50" /> AI only
          </span>
          <span className="flex items-center gap-1.5">
            <span
              className="h-2 w-2 rounded-full"
              style={{ background: "var(--gradient-brand)" }}
            />{" "}
            AI + rules
          </span>
        </div>
      </section>

      <section className="mt-4 grid gap-3 xl:grid-cols-2">
        <AttributeRecall />
        <DatasetTable />
      </section>

      <ErrorList />

      <section className="panel mt-4 p-5">
        <div className="mb-3 flex items-center gap-2">
          <Terminal className="h-4 w-4 text-muted-foreground" />
          <h2 className="text-sm font-medium">Reproduce these numbers</h2>
        </div>
        <pre className="overflow-x-auto rounded-lg bg-muted/50 p-3 font-mono text-xs">
          {`backend\\.venv\\Scripts\\python.exe eval\\run_eval.py            # real Gemini calls
backend\\.venv\\Scripts\\python.exe eval\\run_eval.py --rescore  # re-score saved predictions`}
        </pre>
        <p className="mt-3 text-xs text-muted-foreground">
          Models served: {models || "—"}. Gold labels:{" "}
          <a
            className="underline"
            href={`${REPO_URL}/tree/main/eval/gold`}
            target="_blank"
            rel="noreferrer"
          >
            eval/gold
          </a>
          . Full results with every error:{" "}
          <a
            className="underline"
            href={`${REPO_URL}/blob/main/results/metrics.json`}
            target="_blank"
            rel="noreferrer"
          >
            results/metrics.json
          </a>
          .
        </p>
      </section>
    </AppShell>
  );
}

function Headline({
  label,
  value,
  detail,
  good,
}: {
  label: string;
  value: string;
  detail: string;
  good?: boolean;
}) {
  return (
    <div className="panel p-5">
      <p className="mono-label">{label}</p>
      <p
        className={cn(
          "mt-2 font-mono text-3xl",
          good === true && "text-emerald-400",
          good === false && "text-amber-400",
        )}
      >
        {value}
      </p>
      <p className="mt-2 text-xs text-muted-foreground">{detail}</p>
    </div>
  );
}

function CompareRow({ label, before, after }: { label: string; before: Ratio; after: Ratio }) {
  return (
    <div>
      <div className="mb-1.5 flex items-baseline justify-between text-sm">
        <span>{label}</span>
        <span className="font-mono text-xs text-muted-foreground">
          {pct(before)} → <span className="text-foreground">{pct(after)}</span>
        </span>
      </div>
      <div className="space-y-1">
        <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
          <div
            className="h-full rounded-full bg-muted-foreground/50"
            style={{ width: `${(before ?? 0) * 100}%` }}
          />
        </div>
        <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
          <div
            className="h-full rounded-full"
            style={{ width: `${(after ?? 0) * 100}%`, background: "var(--gradient-brand)" }}
          />
        </div>
      </div>
    </div>
  );
}

function AttributeRecall() {
  const totals = new Map<string, { found: number; total: number }>();
  for (const d of metrics.datasets) {
    for (const [key, v] of Object.entries(d.attributes.ai_plus_rules.recall_by_attribute)) {
      const t = totals.get(key) ?? { found: 0, total: 0 };
      totals.set(key, { found: t.found + v.found, total: t.total + v.total });
    }
  }
  const rows = [...totals.entries()].sort((a, b) => b[1].total - a[1].total);
  return (
    <div className="panel overflow-hidden">
      <div className="flex items-center gap-2 border-b border-hairline px-5 py-4">
        <ListChecks className="h-4 w-4 text-muted-foreground" />
        <h2 className="text-sm font-medium">Recall by attribute (AI + rules)</h2>
      </div>
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-hairline text-left">
            <th className="mono-label px-5 py-3">Attribute</th>
            <th className="mono-label px-5 py-3">Found</th>
            <th className="mono-label w-[45%] px-5 py-3">Recall</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([key, v]) => {
            const recall = v.total ? v.found / v.total : 0;
            return (
              <tr key={key} className="border-b border-hairline/60 last:border-0">
                <td className="px-5 py-3 font-medium capitalize">{key}</td>
                <td className="px-5 py-3 font-mono text-muted-foreground">
                  {v.found} / {v.total}
                </td>
                <td className="px-5 py-3">
                  <div className="flex items-center gap-3">
                    <div className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
                      <div
                        className="h-full rounded-full"
                        style={{ width: `${recall * 100}%`, background: "var(--gradient-brand)" }}
                      />
                    </div>
                    <span className="w-12 text-right font-mono text-xs">{pct(recall)}</span>
                  </div>
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

function DatasetTable() {
  return (
    <div className="panel overflow-hidden">
      <div className="flex items-center gap-2 border-b border-hairline px-5 py-4">
        <FlaskConical className="h-4 w-4 text-muted-foreground" />
        <h2 className="text-sm font-medium">Per catalogue</h2>
      </div>
      <div className="divide-y divide-hairline/60">
        {metrics.datasets.map((d) => {
          const heldOut = d.role.startsWith("held-out");
          return (
            <div key={d.dataset} className="px-5 py-4">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-sm">{d.dataset}</span>
                <span
                  className={cn(
                    "mono-label rounded-md px-2 py-0.5",
                    heldOut
                      ? "bg-emerald-500/10 text-emerald-400"
                      : "bg-muted text-muted-foreground",
                  )}
                >
                  {heldOut ? "held-out" : "development"}
                </span>
              </div>
              <dl className="mt-3 grid grid-cols-2 gap-x-6 gap-y-2 text-xs sm:grid-cols-3">
                <Stat label="Rows processed" value={`${d.rows_processed} / ${d.rows_labelled}`} />
                <Stat label="Attribute F1" value={pct(d.attributes.ai_plus_rules.f1)} />
                <Stat label="Identity acc." value={pct(d.identity.accuracy)} />
                <Stat label="Status acc." value={pct(d.status.accuracy)} />
                <Stat
                  label="Duplicates"
                  value={d.duplicates.correct ? `${d.duplicates.skipped.length} caught` : "missed"}
                />
                <Stat
                  label="LLM p50 / p95"
                  value={`${d.latency.p50_s ?? "—"} / ${d.latency.p95_s ?? "—"} s`}
                />
              </dl>
            </div>
          );
        })}
      </div>
    </div>
  );
}

function Stat({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-muted-foreground">{label}</dt>
      <dd className="mt-0.5 font-mono text-sm">{value}</dd>
    </div>
  );
}

function ErrorList() {
  const errors = metrics.datasets.flatMap((d) => [
    ...d.identity.errors.map((e) => ({
      dataset: d.dataset,
      row: e.row,
      what: e.field.replace(/_/g, " "),
      expected: formatGold(e.expected),
      got: e.predicted ?? "(blank)",
    })),
    ...d.attributes.ai_plus_rules.errors.map((e) => ({
      dataset: d.dataset,
      row: e.row,
      what: e.attribute,
      expected: formatGold(e.expected),
      got: e.predicted?.filter(Boolean).join(", ") || "(not extracted)",
    })),
    ...d.status.errors.map((e) => ({
      dataset: d.dataset,
      row: e.row,
      what: "status",
      expected: e.expected,
      got: e.predicted,
    })),
  ]);
  return (
    <section className="panel mt-4 overflow-hidden">
      <div className="flex items-center gap-2 border-b border-hairline px-5 py-4">
        <TriangleAlert className="h-4 w-4 text-muted-foreground" />
        <h2 className="text-sm font-medium">Every mistake in this run ({errors.length})</h2>
      </div>
      {errors.length === 0 ? (
        <p className="px-5 py-4 text-sm text-muted-foreground">No mistakes against the labels.</p>
      ) : (
        <div className="max-h-[420px] overflow-auto">
          <table className="w-full text-sm">
            <thead className="sticky top-0 bg-surface">
              <tr className="border-b border-hairline text-left">
                <th className="mono-label px-5 py-3">Catalogue</th>
                <th className="mono-label px-5 py-3">Row</th>
                <th className="mono-label px-5 py-3">Field</th>
                <th className="mono-label px-5 py-3">Expected</th>
                <th className="mono-label px-5 py-3">Got</th>
              </tr>
            </thead>
            <tbody>
              {errors.map((e, i) => (
                <tr key={i} className="border-b border-hairline/60 last:border-0">
                  <td className="px-5 py-2.5 font-mono text-xs text-muted-foreground">
                    {e.dataset}
                  </td>
                  <td className="px-5 py-2.5 font-mono text-xs">{e.row}</td>
                  <td className="px-5 py-2.5 capitalize">{e.what}</td>
                  <td className="px-5 py-2.5 font-mono text-xs text-emerald-400">{e.expected}</td>
                  <td className="px-5 py-2.5 font-mono text-xs text-amber-400">{e.got}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
