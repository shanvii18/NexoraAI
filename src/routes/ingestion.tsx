import { createFileRoute } from "@tanstack/react-router";
import { useCallback, useEffect, useRef, useState } from "react";
import { toast } from "sonner";
import {
  UploadCloud,
  FileSpreadsheet,
  X,
  Check,
  Loader2,
  CircleAlert,
  Play,
} from "lucide-react";
import { AppShell, PageHeader } from "@/components/layout/AppShell";
import { pipelineStages } from "@/data/mock";
import { cn } from "@/lib/utils";
import {
  downloadCsv,
  runPipeline,
  uploadCatalogue,
} from "@/lib/api";

export const Route = createFileRoute("/ingestion")({
  head: () => ({
    meta: [
      { title: "Ingestion — NEXORA" },
      {
        name: "description",
        content:
          "Upload CSV or XLSX supplier catalogues and watch the NEXORA enrichment pipeline ingest, extract, normalize, validate and enrich every row.",
      },
      { property: "og:title", content: "Ingestion — NEXORA" },
      {
        property: "og:description",
        content: "Drag-and-drop catalogue ingestion with a live enrichment pipeline view.",
      },
    ],
  }),
  component: IngestionPage,
});

interface UploadedFile {
  name: string;
  size: string;
  rows: number;
  status: "valid" | "warning";
  note: string;
}

const seeded: UploadedFile[] = [
  {
    name: "grainger_valves_q3.csv",
    size: "8.4 MB",
    rows: 12480,
    status: "valid",
    note: "Header row detected · 34 columns mapped",
  },
];

function IngestionPage() {
  const [files, setFiles] = useState<UploadedFile[]>(seeded);
  const [fileObjects, setFileObjects] = useState<File[]>([]);
  const [dragging, setDragging] = useState(false);
  const [stage, setStage] = useState(-1);
  const [pipelineBusy, setPipelineBusy] = useState(false);
  const [delivery, setDelivery] = useState<{
    csv: string;
    filename: string;
  } | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const enrichStaged = useCallback(async (staged: File[]) => {
    for (const f of staged) {
      try {
        const res = await uploadCatalogue(f);
        setFiles((prev) =>
          prev.map((sf) =>
            sf.name === f.name
              ? {
                  ...sf,
                  rows: res.profile.rows,
                  note: `Header row detected · ${res.profile.columns} columns profiled`,
                }
              : sf,
          ),
        );
      } catch {
        // Keep the local estimate when the backend is unreachable.
      }
    }
  }, []);

  const addFiles = useCallback(
    (list: FileList | null) => {
      const incoming = Array.from(list ?? []);
      if (!incoming.length) return;
      setFiles((prev) => [
        ...prev,
        ...incoming.map((f) => ({
          name: f.name,
          size: `${(f.size / 1024 / 1024).toFixed(1)} MB`,
          rows: Math.max(120, Math.round(f.size / 260)),
          status: (f.name.endsWith(".csv") || f.name.endsWith(".xlsx")
            ? "valid"
            : "warning") as "valid" | "warning",
          note: f.name.match(/\.(csv|xlsx)$/i)
            ? "Header row detected · schema inferred"
            : "Unsupported extension — CSV or XLSX required",
        })),
      ]);
      setFileObjects((prev) => [...prev, ...incoming]);
      toast.success(`${incoming.length} file(s) staged for enrichment`);
      void enrichStaged(incoming);
    },
    [enrichStaged],
  );

  const handleStart = useCallback(async () => {
    setStage(0);
    setDelivery(null);
    const target = fileObjects[0];
    if (!target) return;
    setPipelineBusy(true);
    try {
      const result = await runPipeline(target, true);
      if (result.product_count > 0 || result.delivery_csv.trim()) {
        const base = target.name.replace(/\.[^.]+$/, "");
        setDelivery({
          csv: result.delivery_csv,
          filename: `nexora_delivery_${base}.csv`,
        });
        toast.success(
          `Enrichment complete — ${result.succeeded} commerce-ready, ${result.failed} failed`,
        );
      }
    } catch (err) {
      toast.error(
        `Pipeline error: ${err instanceof Error ? err.message : "unknown"}`,
      );
    } finally {
      setPipelineBusy(false);
    }
  }, [fileObjects]);

  useEffect(() => {
    if (stage < 0 || stage >= pipelineStages.length) return;
    const t = setTimeout(() => setStage((s) => s + 1), 1100);
    return () => clearTimeout(t);
  }, [stage]);

  useEffect(() => {
    if (stage === pipelineStages.length) {
      toast.success("Enrichment complete — 12,480 records commerce-ready");
    }
  }, [stage]);

  const running = stage >= 0 && stage < pipelineStages.length;

  return (
    <AppShell>
      <PageHeader
        eyebrow="Pipeline / Ingestion"
        title="Product Ingestion"
        description="Drop a supplier catalogue to run it through the NEXORA enrichment pipeline. CSV and XLSX are supported."
        actions={
          <button
            disabled={!files.length || running || pipelineBusy}
            onClick={() => handleStart()}
            className="inline-flex items-center gap-2 rounded-lg px-4 py-2.5 text-sm font-medium text-primary-foreground transition-all duration-300 hover:glow-ring disabled:cursor-not-allowed disabled:opacity-50"
            style={{ background: "var(--gradient-brand)" }}
          >
            {running ? <Loader2 className="h-4 w-4 animate-spin" /> : <Play className="h-4 w-4" />}
            {running ? "Enriching…" : "Start Enrichment"}
          </button>
        }
      />

      <div
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          addFiles(e.dataTransfer.files);
        }}
        onClick={() => inputRef.current?.click()}
        className={cn(
          "relative cursor-pointer overflow-hidden rounded-2xl border border-dashed p-12 text-center transition-all duration-300",
          dragging
            ? "border-primary bg-primary/5 glow-ring"
            : "border-hairline bg-surface hover:border-primary/45",
        )}
      >
        <div className="pointer-events-none absolute inset-0 grid-backdrop opacity-50" />
        <input
          ref={inputRef}
          type="file"
          multiple
          accept=".csv,.xlsx"
          className="hidden"
          onChange={(e) => addFiles(e.target.files)}
        />
        <div className="relative">
          <span
            className={cn(
              "mx-auto grid h-16 w-16 place-items-center rounded-2xl border border-hairline bg-surface-raised transition-transform duration-300",
              dragging && "scale-110",
            )}
          >
            <UploadCloud className="h-7 w-7 text-primary" />
          </span>
          <h2 className="mt-5 text-xl font-semibold">Drop your catalogue here</h2>
          <p className="mt-2 text-sm text-muted-foreground">
            or click to browse — CSV and XLSX up to 250 MB
          </p>
          <div className="mt-5 flex justify-center gap-2">
            {["CSV", "XLSX"].map((f) => (
              <span
                key={f}
                className="rounded-md border border-hairline bg-surface-raised px-2.5 py-1 font-mono text-[10px] tracking-[0.12em] text-muted-foreground"
              >
                {f}
              </span>
            ))}
          </div>
        </div>
      </div>

      <section className="panel mt-6 overflow-hidden">
        <div className="border-b border-hairline px-5 py-4">
          <h3 className="text-sm font-semibold">Staged files</h3>
          <p className="mt-1 text-xs text-muted-foreground">
            Parsed locally and profiled before enrichment starts
          </p>
        </div>
        {files.length === 0 ? (
          <div className="px-5 py-14 text-center">
            <FileSpreadsheet className="mx-auto h-8 w-8 text-muted-foreground/50" />
            <p className="mt-3 text-sm font-medium">No files staged</p>
            <p className="mt-1 text-xs text-muted-foreground">
              Drop a catalogue above to profile its schema.
            </p>
          </div>
        ) : (
          <ul className="divide-y divide-[var(--hairline)]">
            {files.map((f, i) => (
              <li key={f.name + i} className="flex flex-wrap items-center gap-4 px-5 py-4">
                <span className="grid h-10 w-10 place-items-center rounded-lg border border-hairline bg-surface-raised">
                  <FileSpreadsheet className="h-4 w-4 text-primary" />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">{f.name}</p>
                  <p className="mt-0.5 font-mono text-[11px] text-muted-foreground">
                    {f.size} · {f.rows.toLocaleString()} rows detected
                  </p>
                </div>
                <span className="text-xs text-muted-foreground">{f.note}</span>
                <span
                  className={cn(
                    "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.1em]",
                    f.status === "valid"
                      ? "border-[color-mix(in_oklab,var(--success)_35%,transparent)] bg-[color-mix(in_oklab,var(--success)_12%,transparent)] text-success"
                      : "border-[color-mix(in_oklab,var(--warning)_35%,transparent)] bg-[color-mix(in_oklab,var(--warning)_12%,transparent)] text-warning",
                  )}
                >
                  {f.status === "valid" ? (
                    <Check className="h-3 w-3" />
                  ) : (
                    <CircleAlert className="h-3 w-3" />
                  )}
                  {f.status === "valid" ? "Schema valid" : "Check schema"}
                </span>
                <button
                  onClick={() => setFiles((prev) => prev.filter((_, idx) => idx !== i))}
                  className="grid h-8 w-8 place-items-center rounded-lg border border-hairline text-muted-foreground transition-colors hover:border-destructive/50 hover:text-destructive"
                  aria-label={`Remove ${f.name}`}
                >
                  <X className="h-3.5 w-3.5" />
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="panel mt-4 p-5">
        <div className="mb-6 flex items-center justify-between">
          <div>
            <h3 className="text-sm font-semibold">Enrichment pipeline</h3>
            <p className="mt-1 text-xs text-muted-foreground">
              Six deterministic stages with per-stage validation gates
            </p>
          </div>
          <span className="mono-label">
            {stage < 0 ? "Idle" : stage >= pipelineStages.length ? "Complete" : "Running"}
          </span>
        </div>

        <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-6">
          {pipelineStages.map((s, i) => {
            const done = stage > i || stage >= pipelineStages.length;
            const active = stage === i;
            return (
              <div
                key={s.key}
                className={cn(
                  "relative rounded-xl border p-4 transition-all duration-500",
                  done
                    ? "border-[color-mix(in_oklab,var(--success)_35%,transparent)] bg-[color-mix(in_oklab,var(--success)_7%,transparent)]"
                    : active
                      ? "border-primary/50 bg-primary/5 glow-ring"
                      : "border-hairline bg-surface-raised",
                )}
              >
                <div className="flex items-center justify-between">
                  <span className="font-mono text-[10px] tracking-[0.18em] text-muted-foreground">
                    0{i + 1}
                  </span>
                  {done ? (
                    <Check className="h-3.5 w-3.5 text-success" />
                  ) : active ? (
                    <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" />
                  ) : (
                    <span className="h-1.5 w-1.5 rounded-full bg-muted-foreground/40" />
                  )}
                </div>
                <p className="mt-3 font-display text-sm font-semibold tracking-[0.08em]">{s.key}</p>
                <p className="mt-1.5 text-[11px] leading-relaxed text-muted-foreground">
                  {s.detail}
                </p>
                <div className="mt-3 h-0.5 w-full overflow-hidden rounded-full bg-muted">
                  <div
                    className="h-full rounded-full transition-all duration-700"
                    style={{
                      width: done ? "100%" : active ? "60%" : "0%",
                      background: done ? "var(--success)" : "var(--gradient-brand)",
                    }}
                  />
                </div>
              </div>
            );
          })}
        </div>
      </section>

      {delivery && (
        <section className="panel mt-4 flex flex-wrap items-center justify-between gap-4 p-5">
          <div>
            <h3 className="text-sm font-semibold">Delivery export ready</h3>
            <p className="mt-1 text-xs text-muted-foreground">
              Commerce-ready records have been normalized into the delivery format.
            </p>
          </div>
          <button
            onClick={() => downloadCsv(delivery.filename, delivery.csv)}
            className="inline-flex items-center gap-2 rounded-lg px-4 py-2.5 text-sm font-medium text-primary-foreground transition-all duration-300 hover:glow-ring"
            style={{ background: "var(--gradient-brand)" }}
          >
            Download delivery CSV
          </button>
        </section>
      )}
    </AppShell>
  );
}
