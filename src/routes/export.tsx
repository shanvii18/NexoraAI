import { createFileRoute, Link } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { Download, FileJson, FileSpreadsheet, Loader2 } from "lucide-react";
import { AppShell, PageHeader } from "@/components/layout/AppShell";
import { StatusBadge } from "@/components/common/status";
import { exportUrl, useCatalogue } from "@/lib/live-data";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/export")({
  head: () => ({
    meta: [
      { title: "Export — NEXORA" },
      {
        name: "description",
        content:
          "Export validated product records as a flat delivery CSV or full JSON with evidence and review history.",
      },
      { property: "og:title", content: "Export — NEXORA" },
      {
        property: "og:description",
        content: "Download commerce-ready product data as CSV or JSON.",
      },
    ],
  }),
  component: ExportPage,
});

type Format = "csv" | "json";
type Scope = "all" | "approved" | "needs_review";

const FORMATS: { key: Format; label: string; detail: string; icon: typeof FileJson }[] = [
  {
    key: "csv",
    label: "CSV",
    detail: "Delivery format: one row per product, attributes as JSON in one column",
    icon: FileSpreadsheet,
  },
  {
    key: "json",
    label: "JSON",
    detail: "Full records: attributes, quality, original supplier row, review history",
    icon: FileJson,
  },
];

const SCOPES: { key: Scope; label: string; detail: string }[] = [
  { key: "approved", label: "Approved", detail: "VALID records, ready to publish" },
  { key: "needs_review", label: "Needs review", detail: "NEEDS_REVIEW and WARNING" },
  { key: "all", label: "All products", detail: "Every stored record" },
];

function ExportPage() {
  const { products, source } = useCatalogue();
  const [format, setFormat] = useState<Format>("csv");
  const [scope, setScope] = useState<Scope>("approved");

  const matching = useMemo(
    () =>
      products.filter((p) =>
        scope === "all"
          ? true
          : scope === "approved"
            ? p.status === "valid"
            : p.status === "needs_review" || p.status === "warning",
      ),
    [products, scope],
  );

  const url = source === "live" ? exportUrl(scope, format) : null;

  return (
    <AppShell>
      <PageHeader
        sampleData={source === "sample"}
        eyebrow="Distribution / Export"
        title="Export commerce-ready data"
        description="Download validated records for a web store, PIM or ERP import."
        actions={
          url ? (
            <a
              href={url}
              download
              className="inline-flex items-center gap-2 rounded-lg px-4 py-2.5 text-sm font-medium text-primary-foreground transition-all hover:glow-ring"
              style={{ background: "var(--gradient-brand)" }}
            >
              <Download className="h-4 w-4" /> Download {format.toUpperCase()} ({matching.length})
            </a>
          ) : (
            <button
              disabled
              title="Connect the backend to export real records"
              className="inline-flex cursor-not-allowed items-center gap-2 rounded-lg px-4 py-2.5 text-sm font-medium text-primary-foreground opacity-50"
              style={{ background: "var(--gradient-brand)" }}
            >
              <Download className="h-4 w-4" /> Download
            </button>
          )
        }
      />

      {source === "sample" && (
        <p className="mb-4 rounded-xl border border-hairline bg-surface p-4 text-xs text-muted-foreground">
          Exports come from the backend database. Connect the backend and run a catalogue on the{" "}
          <Link to="/ingestion" className="text-primary hover:underline">
            Ingestion
          </Link>{" "}
          page to download real files. The preview below uses sample records.
        </p>
      )}

      <div className="grid gap-4 lg:grid-cols-2">
        <section className="panel p-5">
          <h3 className="text-sm font-semibold">Format</h3>
          <div className="mt-4 grid gap-3">
            {FORMATS.map((f) => (
              <button
                key={f.key}
                onClick={() => setFormat(f.key)}
                className={cn(
                  "flex items-start gap-3 rounded-xl border p-4 text-left transition-colors",
                  format === f.key
                    ? "border-primary/50 bg-primary/5"
                    : "border-hairline hover:border-primary/30",
                )}
              >
                <f.icon className="mt-0.5 h-5 w-5 text-primary" />
                <span>
                  <span className="block text-sm font-medium">{f.label}</span>
                  <span className="mt-0.5 block text-xs text-muted-foreground">{f.detail}</span>
                </span>
              </button>
            ))}
          </div>
        </section>

        <section className="panel p-5">
          <h3 className="text-sm font-semibold">Records</h3>
          <div className="mt-4 grid gap-3">
            {SCOPES.map((s) => (
              <button
                key={s.key}
                onClick={() => setScope(s.key)}
                className={cn(
                  "flex items-center justify-between rounded-xl border p-4 text-left transition-colors",
                  scope === s.key
                    ? "border-primary/50 bg-primary/5"
                    : "border-hairline hover:border-primary/30",
                )}
              >
                <span>
                  <span className="block text-sm font-medium">{s.label}</span>
                  <span className="mt-0.5 block text-xs text-muted-foreground">{s.detail}</span>
                </span>
              </button>
            ))}
          </div>
        </section>
      </div>

      <section className="panel mt-4 overflow-hidden">
        <div className="flex items-center justify-between border-b border-hairline px-5 py-4">
          <div>
            <h3 className="text-sm font-semibold">Preview</h3>
            <p className="mt-1 text-xs text-muted-foreground">
              {matching.length} record{matching.length === 1 ? "" : "s"} will be exported
            </p>
          </div>
        </div>
        {source === "loading" ? (
          <div className="flex items-center justify-center gap-2 py-12 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading…
          </div>
        ) : matching.length === 0 ? (
          <p className="px-5 py-12 text-center text-sm text-muted-foreground">
            No records match this filter yet.
          </p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-sm">
              <thead>
                <tr className="border-b border-hairline">
                  {["MPN", "Product", "Manufacturer", "Attributes", "Status"].map((h) => (
                    <th key={h} className="mono-label px-5 py-2.5 text-left font-normal">
                      {h}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {matching.slice(0, 8).map((p) => (
                  <tr key={p.id} className="border-b border-hairline/70 last:border-0">
                    <td className="px-5 py-3 font-mono text-xs">{p.mpn}</td>
                    <td className="max-w-[300px] truncate px-5 py-3">{p.title}</td>
                    <td className="px-5 py-3 text-muted-foreground">{p.manufacturer}</td>
                    <td className="px-5 py-3 font-mono text-xs">{p.attributeCount}</td>
                    <td className="px-5 py-3">
                      <StatusBadge status={p.status} />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
            {matching.length > 8 && (
              <p className="border-t border-hairline px-5 py-3 font-mono text-[11px] text-muted-foreground">
                …and {matching.length - 8} more in the file
              </p>
            )}
          </div>
        )}
      </section>
    </AppShell>
  );
}
