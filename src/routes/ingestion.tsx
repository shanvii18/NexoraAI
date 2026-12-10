import { createFileRoute } from "@tanstack/react-router";
import { useCallback, useRef, useState, type ReactNode } from "react";
import { toast } from "sonner";
import {
  UploadCloud,
  FileSpreadsheet,
  X,
  Check,
  Loader2,
  CircleAlert,
  Play,
  PlugZap,
} from "lucide-react";
import { AppShell, PageHeader } from "@/components/layout/AppShell";
import { pipelineStages } from "@/data/mock";
import { cn } from "@/lib/utils";
import { useAuthConfig, useSession } from "@/lib/auth";
import {
  API_BASE,
  BackendNotConfiguredError,
  downloadCsv,
  runPipeline,
  uploadCatalogue,
  type PipelineResult,
} from "@/lib/api";
import { resetBackendStatus, useBackendStatus } from "@/hooks/use-backend-status";
import { useQueryClient } from "@tanstack/react-query";
import { Link } from "@tanstack/react-router";

export const Route = createFileRoute("/ingestion")({
  head: () => ({
    meta: [
      { title: "Ingestion — NEXORA" },
      {
        name: "description",
        content:
          "Upload CSV or XLSX supplier catalogues and run them through the NEXORA enrichment pipeline: ingest, map, extract, validate, store and deliver.",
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

type FileState = "profiling" | "valid" | "invalid" | "unprofiled";
type RunPhase = "idle" | "running" | "done" | "failed";

interface StagedFile {
  id: string;
  file: File;
  rows: number | null;
  columns: number | null;
  state: FileState;
  note: string;
}

const SUPPORTED = /\.(csv|xlsx)$/i;
const SAMPLE_NAME = "riverside_supply_catalogue.csv";
const SAMPLE_URL = `/samples/${SAMPLE_NAME}`;

function formatSize(bytes: number): string {
  return bytes < 1024 * 1024
    ? `${(bytes / 1024).toFixed(1)} KB`
    : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

function errorMessage(err: unknown): string {
  return err instanceof Error ? err.message : "Unknown error";
}

function IngestionPage() {
  const backend = useBackendStatus();
  const queryClient = useQueryClient();
  const [files, setFiles] = useState<StagedFile[]>([]);
  const [dragging, setDragging] = useState(false);
  const [phase, setPhase] = useState<RunPhase>("idle");
  const [result, setResult] = useState<PipelineResult | null>(null);
  const [runError, setRunError] = useState<string | null>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  const updateFile = useCallback((id: string, patch: Partial<StagedFile>) => {
    setFiles((prev) => prev.map((f) => (f.id === id ? { ...f, ...patch } : f)));
  }, []);

  const profile = useCallback(
    async (staged: StagedFile) => {
      try {
        const res = await uploadCatalogue(staged.file);
        updateFile(staged.id, {
          state: "valid",
          rows: res.profile.rows,
          columns: res.profile.columns,
          note: `${res.profile.columns} columns · ${res.profile.duplicate_rows} duplicate rows`,
        });
      } catch (err) {
        // fetch() throws TypeError on network failure; HTTP errors carry the API's detail.
        const notConnected = err instanceof BackendNotConfiguredError || err instanceof TypeError;
        updateFile(staged.id, {
          state: notConnected ? "unprofiled" : "invalid",
          note: notConnected ? "Backend not connected — not profiled" : errorMessage(err),
        });
      }
    },
    [updateFile],
  );

  const addFiles = useCallback(
    (list: FileList | File[] | null) => {
      const incoming = Array.from(list ?? []).map<StagedFile>((file) => {
        const supported = SUPPORTED.test(file.name);
        return {
          id: crypto.randomUUID(),
          file,
          rows: null,
          columns: null,
          state: supported ? "profiling" : "invalid",
          note: supported ? "Profiling…" : "Unsupported file type — CSV or XLSX required",
        };
      });
      if (!incoming.length) return;
      setFiles((prev) => [...prev, ...incoming]);
      incoming.filter((f) => f.state === "profiling").forEach((f) => void profile(f));
    },
    [profile],
  );

  const target = files.find((f) => f.state === "valid");
  const canRun = backend === "online" && !!target && phase !== "running";

  const loadSample = useCallback(async () => {
    try {
      const response = await fetch(SAMPLE_URL);
      if (!response.ok) throw new Error(`HTTP ${response.status}`);
      const blob = await response.blob();
      addFiles([new File([blob], SAMPLE_NAME, { type: "text/csv" })]);
    } catch (err) {
      toast.error(`Could not load the sample: ${errorMessage(err)}`);
    }
  }, [addFiles]);

  const handleStart = useCallback(async () => {
    if (!target) return;
    setPhase("running");
    setResult(null);
    setRunError(null);
    try {
      const res = await runPipeline(target.file, true);
      setResult(res);
      // Products, review queue and dashboard all change after a run.
      void queryClient.invalidateQueries();
      setPhase("done");
      toast.success(
        `Processed ${res.total_rows} rows — ${res.succeeded} succeeded, ${res.failed} failed`,
      );
    } catch (err) {
      setRunError(errorMessage(err));
      setPhase("failed");
      toast.error(`Pipeline error: ${errorMessage(err)}`);
    }
  }, [target, queryClient]);

  return (
    <AppShell>
      <PageHeader
        eyebrow="Pipeline / Ingestion"
        title="Product Ingestion"
        description="Drop a supplier catalogue to run it through the NEXORA enrichment pipeline. CSV and XLSX are supported."
        actions={
          <button
            disabled={!canRun}
            onClick={() => void handleStart()}
            title={
              backend !== "online"
                ? "Connect the backend to run the pipeline"
                : !target
                  ? "Add a valid CSV or XLSX file first"
                  : `Run the pipeline on ${target.file.name}`
            }
            className="inline-flex items-center gap-2 rounded-lg px-4 py-2.5 text-sm font-medium text-primary-foreground transition-all duration-300 hover:glow-ring disabled:cursor-not-allowed disabled:opacity-50"
            style={{ background: "var(--gradient-brand)" }}
          >
            {phase === "running" ? (
              <Loader2 className="h-4 w-4 animate-spin" />
            ) : (
              <Play className="h-4 w-4" />
            )}
            {phase === "running" ? "Enriching…" : "Start Enrichment"}
          </button>
        }
      />

      <BackendNotice status={backend} />
      <SignInNotice />

      <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-hairline bg-surface p-4">
        <div className="min-w-0">
          <p className="text-sm font-medium">No catalogue handy?</p>
          <p className="mt-0.5 text-xs text-muted-foreground">
            Use a realistic messy supplier file: 14 rows of pumps, valves, motors and fittings with
            mixed units, a duplicate and missing fields. Brands are fictional.
          </p>
        </div>
        <div className="flex gap-2">
          <a
            href={SAMPLE_URL}
            download
            className="rounded-lg border border-hairline px-3 py-2 text-xs transition-colors hover:border-primary/45"
          >
            Download CSV
          </a>
          <button
            onClick={() => void loadSample()}
            disabled={phase === "running"}
            className="rounded-lg border border-primary/40 bg-primary/10 px-3 py-2 text-xs font-medium text-primary transition-colors hover:bg-primary/15 disabled:opacity-50"
          >
            Use sample catalogue
          </button>
        </div>
      </div>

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
          onChange={(e) => {
            addFiles(e.target.files);
            e.target.value = ""; // allow re-selecting the same file
          }}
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
            or click to browse — CSV and XLSX up to 25 MB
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
            Profiled by the backend before enrichment. The first valid file is processed.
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
            {files.map((f) => (
              <li key={f.id} className="flex flex-wrap items-center gap-4 px-5 py-4">
                <span className="grid h-10 w-10 place-items-center rounded-lg border border-hairline bg-surface-raised">
                  <FileSpreadsheet className="h-4 w-4 text-primary" />
                </span>
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">{f.file.name}</p>
                  <p className="mt-0.5 font-mono text-[11px] text-muted-foreground">
                    {formatSize(f.file.size)}
                    {f.rows !== null && ` · ${f.rows.toLocaleString()} rows`}
                  </p>
                </div>
                <span className="text-xs text-muted-foreground">{f.note}</span>
                <FileStateBadge state={f.state} />
                <button
                  onClick={() => setFiles((prev) => prev.filter((x) => x.id !== f.id))}
                  disabled={phase === "running"}
                  className="grid h-8 w-8 place-items-center rounded-lg border border-hairline text-muted-foreground transition-colors hover:border-destructive/50 hover:text-destructive disabled:opacity-40"
                  aria-label={`Remove ${f.file.name}`}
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
              The stages the backend runs for every row
            </p>
          </div>
          <span className="mono-label">
            {{ idle: "Idle", running: "Running", done: "Complete", failed: "Failed" }[phase]}
          </span>
        </div>

        <div className="grid gap-3 md:grid-cols-3 xl:grid-cols-6">
          {pipelineStages.map((s, i) => (
            <div
              key={s.key}
              className={cn(
                "relative rounded-xl border p-4 transition-all duration-500",
                phase === "done"
                  ? "border-[color-mix(in_oklab,var(--success)_35%,transparent)] bg-[color-mix(in_oklab,var(--success)_7%,transparent)]"
                  : phase === "failed"
                    ? "border-destructive/40 bg-destructive/5"
                    : phase === "running"
                      ? "border-primary/50 bg-primary/5"
                      : "border-hairline bg-surface-raised",
              )}
            >
              <div className="flex items-center justify-between">
                <span className="font-mono text-[10px] tracking-[0.18em] text-muted-foreground">
                  0{i + 1}
                </span>
                {phase === "done" ? (
                  <Check className="h-3.5 w-3.5 text-success" />
                ) : phase === "failed" ? (
                  <CircleAlert className="h-3.5 w-3.5 text-destructive" />
                ) : phase === "running" ? (
                  <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" />
                ) : (
                  <span className="h-1.5 w-1.5 rounded-full bg-muted-foreground/40" />
                )}
              </div>
              <p className="mt-3 font-display text-sm font-semibold tracking-[0.08em]">{s.key}</p>
              <p className="mt-1.5 text-[11px] leading-relaxed text-muted-foreground">{s.detail}</p>
            </div>
          ))}
        </div>

        {phase === "failed" && runError && (
          <p className="mt-4 text-sm text-destructive">Run failed: {runError}</p>
        )}
      </section>

      {result && <RunSummary result={result} sourceName={target?.file.name ?? result.filename} />}
    </AppShell>
  );
}

function BackendNotice({ status }: { status: ReturnType<typeof useBackendStatus> }) {
  if (status === "online") return null;
  if (status === "checking") {
    return (
      <div className="mb-6 flex items-center gap-3 rounded-xl border border-hairline bg-surface-raised p-4 text-sm">
        <Loader2 className="h-4 w-4 shrink-0 animate-spin text-primary" />
        <p className="text-xs text-muted-foreground">
          Connecting to the backend… the free hosting tier sleeps when idle and can take up to a
          minute to wake.
        </p>
      </div>
    );
  }
  return (
    <div className="mb-6 flex flex-wrap items-start gap-3 rounded-xl border border-[color-mix(in_oklab,var(--warning)_35%,transparent)] bg-[color-mix(in_oklab,var(--warning)_8%,transparent)] p-4 text-sm">
      <PlugZap className="mt-0.5 h-4 w-4 shrink-0 text-warning" />
      <div className="min-w-0 flex-1">
        <p className="font-medium">Backend not connected</p>
        <p className="mt-1 text-xs text-muted-foreground">
          {status === "not-configured"
            ? "This deployment has no API configured, so catalogues can't be processed here. Run the FastAPI backend locally (see the README) to try the full pipeline."
            : `The NEXORA API at ${API_BASE} is not responding (or a different app is using that port). Start the backend and retry.`}
        </p>
      </div>
      {status === "offline" && (
        <button
          onClick={() => {
            resetBackendStatus();
            window.location.reload();
          }}
          className="rounded-lg border border-hairline px-3 py-1.5 text-xs transition-colors hover:border-primary/50"
        >
          Retry
        </button>
      )}
    </div>
  );
}

function FileStateBadge({ state }: { state: FileState }) {
  const styles: Record<FileState, { cls: string; label: string; icon: ReactNode }> = {
    profiling: {
      cls: "border-hairline text-muted-foreground",
      label: "Profiling",
      icon: <Loader2 className="h-3 w-3 animate-spin" />,
    },
    valid: {
      cls: "border-[color-mix(in_oklab,var(--success)_35%,transparent)] bg-[color-mix(in_oklab,var(--success)_12%,transparent)] text-success",
      label: "Schema valid",
      icon: <Check className="h-3 w-3" />,
    },
    unprofiled: {
      cls: "border-[color-mix(in_oklab,var(--warning)_35%,transparent)] bg-[color-mix(in_oklab,var(--warning)_12%,transparent)] text-warning",
      label: "Not profiled",
      icon: <CircleAlert className="h-3 w-3" />,
    },
    invalid: {
      cls: "border-destructive/40 bg-destructive/10 text-destructive",
      label: "Invalid",
      icon: <CircleAlert className="h-3 w-3" />,
    },
  };
  const s = styles[state];
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.1em]",
        s.cls,
      )}
    >
      {s.icon}
      {s.label}
    </span>
  );
}

function RunSummary({ result, sourceName }: { result: PipelineResult; sourceName: string }) {
  const failedRows = result.rows.filter((r) => r.status === "error");
  const stats = [
    { label: "Rows", value: result.total_rows },
    { label: "Succeeded", value: result.succeeded },
    { label: "Failed", value: result.failed },
    { label: "Duplicates skipped", value: result.skipped },
    { label: "Saved to DB", value: result.persisted_count },
  ];
  return (
    <section className="panel mt-4 p-5">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h3 className="text-sm font-semibold">Run result — {result.filename}</h3>
          <p className="mt-1 text-xs text-muted-foreground">
            {result.persistence_error
              ? `Not saved to the database: ${result.persistence_error}`
              : "Numbers below come straight from the pipeline response."}
          </p>
        </div>
        {result.product_count > 0 && (
          <button
            onClick={() =>
              downloadCsv(
                `nexora_delivery_${sourceName.replace(/\.[^.]+$/, "")}.csv`,
                result.delivery_csv,
              )
            }
            className="inline-flex items-center gap-2 rounded-lg px-4 py-2.5 text-sm font-medium text-primary-foreground transition-all duration-300 hover:glow-ring"
            style={{ background: "var(--gradient-brand)" }}
          >
            Download delivery CSV
          </button>
        )}
      </div>
      <dl className="mt-5 grid grid-cols-2 gap-3 md:grid-cols-5">
        {stats.map((s) => (
          <div key={s.label} className="rounded-xl border border-hairline bg-surface-raised p-4">
            <dt className="mono-label">{s.label}</dt>
            <dd className="mt-2 text-2xl font-semibold">{s.value.toLocaleString()}</dd>
          </div>
        ))}
      </dl>
      {result.persisted_count > 0 && (
        <div className="mt-5 flex flex-wrap gap-2">
          <Link
            to="/products"
            className="rounded-lg border border-hairline px-3 py-2 text-xs transition-colors hover:border-primary/45"
          >
            View {result.persisted_count} products →
          </Link>
          {(result.status_counts.NEEDS_REVIEW ?? 0) + (result.status_counts.WARNING ?? 0) > 0 && (
            <Link
              to="/review"
              className="rounded-lg border border-[color-mix(in_oklab,var(--warning)_35%,transparent)] px-3 py-2 text-xs text-warning transition-colors hover:bg-[color-mix(in_oklab,var(--warning)_10%,transparent)]"
            >
              Review{" "}
              {(result.status_counts.NEEDS_REVIEW ?? 0) + (result.status_counts.WARNING ?? 0)}{" "}
              flagged records →
            </Link>
          )}
        </div>
      )}
      {failedRows.length > 0 && (
        <div className="mt-5">
          <p className="mono-label">Failed rows</p>
          <ul className="mt-2 space-y-1 font-mono text-[11px] text-muted-foreground">
            {failedRows.slice(0, 10).map((r) => (
              <li key={r.row_index}>
                Row {r.row_index}: <span className="text-destructive">{r.error}</span>
              </li>
            ))}
            {failedRows.length > 10 && <li>…and {failedRows.length - 10} more</li>}
          </ul>
        </div>
      )}
    </section>
  );
}

/** With authentication on, enrichment needs a reviewer: say so before the click. */
function SignInNotice() {
  const config = useAuthConfig();
  const session = useSession();
  if (!config?.auth_enabled || session) return null;
  return (
    <div className="mb-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-[color-mix(in_oklab,var(--warning)_35%,transparent)] p-4 text-sm">
      <span>
        Running enrichment uses the AI quota, so it needs a reviewer account.
        {config.demo_login ? " A public demo account is on the sign-in page." : ""}
      </span>
      <Link
        to="/login"
        className="rounded-lg border border-hairline px-3 py-2 text-xs transition-colors hover:border-primary/45"
      >
        Sign in →
      </Link>
    </div>
  );
}
