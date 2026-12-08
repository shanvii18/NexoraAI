import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";
import { toast } from "sonner";
import { Download, FileJson, FileSpreadsheet, FileCode2, Share2 } from "lucide-react";
import { AppShell, PageHeader } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { products } from "@/data/mock";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/export")({
  head: () => ({
    meta: [
      { title: "Export — NEXORA" },
      {
        name: "description",
        content:
          "Export commerce-ready product intelligence as CSV, JSON, or channel-mapped feeds for ERP, PIM and marketplace destinations.",
      },
      { property: "og:title", content: "Export — NEXORA" },
      {
        property: "og:description",
        content: "Ship structured product data to ERP, PIM and marketplace channels.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: ExportPage,
});

const formats = [
  { key: "csv", label: "CSV", detail: "Flat file, one row per product", icon: FileSpreadsheet },
  { key: "json", label: "JSON", detail: "Nested attributes + evidence", icon: FileJson },
  { key: "xml", label: "XML", detail: "Channel-mapped catalog feed", icon: FileCode2 },
] as const;

const destinations = [
  { key: "sap", label: "SAP ERP", detail: "Material master sync" },
  { key: "pim", label: "Akeneo PIM", detail: "Attribute + asset push" },
  { key: "amazon", label: "Amazon Business", detail: "Marketplace listing feed" },
  { key: "s3", label: "S3 Bucket", detail: "nexora-exports/prod" },
];

const fieldGroups = [
  { key: "classification", label: "Classification", count: 6 },
  { key: "attributes", label: "Technical attributes", count: 42 },
  { key: "commerce", label: "Commerce content", count: 11 },
  { key: "evidence", label: "Evidence & provenance", count: 4 },
  { key: "assets", label: "Digital assets", count: 3 },
];

const history = [
  { id: "exp-2291", format: "JSON", scope: "All valid products", rows: "24,860", when: "2h ago" },
  { id: "exp-2287", format: "CSV", scope: "Dishwashers", rows: "1,204", when: "Yesterday" },
  { id: "exp-2280", format: "XML", scope: "Valves & fittings", rows: "3,912", when: "3 days ago" },
];

function ExportPage() {
  const [format, setFormat] = useState<string>("json");
  const [destination, setDestination] = useState<string>("s3");
  const [groups, setGroups] = useState<string[]>(["classification", "attributes", "commerce"]);

  const toggle = (key: string) =>
    setGroups((g) => (g.includes(key) ? g.filter((x) => x !== key) : [...g, key]));

  const fieldCount = fieldGroups
    .filter((g) => groups.includes(g.key))
    .reduce((a, g) => a + g.count, 0);

  return (
    <AppShell>
      <PageHeader
        sampleData
        eyebrow="Distribution / Export"
        title="Export commerce-ready data"
        description="Compose a feed from validated records and deliver it to downstream ERP, PIM and marketplace systems."
        actions={
          <Button
            onClick={() =>
              toast.success("Export queued", {
                description: `${format.toUpperCase()} · ${fieldCount} fields · ${destination.toUpperCase()}`,
              })
            }
          >
            <Download className="mr-2 h-4 w-4" />
            Generate export
          </Button>
        }
      />

      <div className="grid gap-3 xl:grid-cols-[1.6fr_1fr]">
        <div className="space-y-3">
          <section className="panel p-5">
            <p className="mono-label">Format</p>
            <div className="mt-3 grid gap-3 sm:grid-cols-3">
              {formats.map((f) => {
                const Icon = f.icon;
                const active = format === f.key;
                return (
                  <button
                    key={f.key}
                    type="button"
                    onClick={() => setFormat(f.key)}
                    className={cn(
                      "rounded-xl border p-4 text-left transition-all duration-200",
                      active
                        ? "border-accent bg-accent/10"
                        : "border-hairline bg-surface hover:border-accent/40",
                    )}
                  >
                    <Icon
                      className={cn("h-4 w-4", active ? "text-accent" : "text-muted-foreground")}
                    />
                    <p className="mt-3 text-sm font-medium">{f.label}</p>
                    <p className="mt-1 text-xs text-muted-foreground">{f.detail}</p>
                  </button>
                );
              })}
            </div>
          </section>

          <section className="panel p-5">
            <p className="mono-label">Field groups</p>
            <div className="mt-3 space-y-2">
              {fieldGroups.map((g) => (
                <label
                  key={g.key}
                  className="flex cursor-pointer items-center justify-between rounded-lg border border-hairline bg-surface px-4 py-3"
                >
                  <span className="flex items-center gap-3">
                    <Checkbox
                      checked={groups.includes(g.key)}
                      onCheckedChange={() => toggle(g.key)}
                    />
                    <span className="text-sm">{g.label}</span>
                  </span>
                  <span className="font-mono text-xs text-muted-foreground">{g.count} fields</span>
                </label>
              ))}
            </div>
          </section>

          <section className="panel overflow-hidden">
            <div className="border-b border-hairline px-5 py-4">
              <h2 className="text-sm font-medium">Recent exports</h2>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-sm">
                <thead>
                  <tr className="border-b border-hairline text-left">
                    <th className="mono-label px-5 py-3">ID</th>
                    <th className="mono-label px-5 py-3">Format</th>
                    <th className="mono-label px-5 py-3">Scope</th>
                    <th className="mono-label px-5 py-3">Rows</th>
                    <th className="mono-label px-5 py-3">When</th>
                  </tr>
                </thead>
                <tbody>
                  {history.map((h) => (
                    <tr key={h.id} className="border-b border-hairline/60 last:border-0">
                      <td className="px-5 py-3.5 font-mono text-xs">{h.id}</td>
                      <td className="px-5 py-3.5">{h.format}</td>
                      <td className="px-5 py-3.5 text-muted-foreground">{h.scope}</td>
                      <td className="px-5 py-3.5 font-mono">{h.rows}</td>
                      <td className="px-5 py-3.5 text-muted-foreground">{h.when}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </section>
        </div>

        <div className="space-y-3">
          <section className="panel p-5">
            <div className="flex items-center gap-2">
              <Share2 className="h-4 w-4 text-muted-foreground" />
              <p className="mono-label">Destination</p>
            </div>
            <div className="mt-3 space-y-2">
              {destinations.map((d) => (
                <button
                  key={d.key}
                  type="button"
                  onClick={() => setDestination(d.key)}
                  className={cn(
                    "w-full rounded-lg border px-4 py-3 text-left transition-all duration-200",
                    destination === d.key
                      ? "border-accent bg-accent/10"
                      : "border-hairline bg-surface hover:border-accent/40",
                  )}
                >
                  <p className="text-sm font-medium">{d.label}</p>
                  <p className="mt-0.5 text-xs text-muted-foreground">{d.detail}</p>
                </button>
              ))}
            </div>
          </section>

          <section className="panel p-5">
            <p className="mono-label">Payload preview</p>
            <div className="mt-3 space-y-2 font-mono text-xs text-muted-foreground">
              <p>records: {products.length.toLocaleString()} (sampled)</p>
              <p>fields: {fieldCount}</p>
              <p>format: {format}</p>
              <p>target: {destination}</p>
            </div>
            <pre className="mt-4 max-h-64 overflow-auto rounded-lg border border-hairline bg-surface p-4 font-mono text-[11px] leading-relaxed">
              {JSON.stringify(
                {
                  id: products[0]?.id,
                  mpn: products[0]?.mpn,
                  category: products[0]?.category,
                  unspsc: products[0]?.unspsc,
                  confidence: products[0]?.confidence,
                },
                null,
                2,
              )}
            </pre>
          </section>
        </div>
      </div>
    </AppShell>
  );
}
