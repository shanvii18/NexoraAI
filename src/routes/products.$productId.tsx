import { createFileRoute, Link } from "@tanstack/react-router";
import {
  ArrowLeft,
  ArrowRight,
  ExternalLink,
  FileText,
  ImageIcon,
  Loader2,
  Quote,
  ShieldCheck,
  TriangleAlert,
  UserCheck,
} from "lucide-react";
import { AppShell, SampleDataBadge } from "@/components/layout/AppShell";
import { StatusBadge, ConfidenceMeter } from "@/components/common/status";
import { Tabs, TabsContent, TabsList, TabsTrigger } from "@/components/ui/tabs";
import { type Attribute } from "@/data/mock";
import { useProduct, type LiveProduct } from "@/lib/live-data";

export const Route = createFileRoute("/products/$productId")({
  head: () => ({
    meta: [
      { title: "Product — NEXORA" },
      {
        name: "description",
        content:
          "Normalized attributes, source evidence and validation state from the NEXORA intelligence pipeline.",
      },
    ],
  }),
  component: ProductDetail,
});

function AttributeTable({ items }: { items: Attribute[] }) {
  if (!items.length)
    return (
      <p className="px-5 py-12 text-center text-sm text-muted-foreground">
        No attributes in this group yet.
      </p>
    );
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[820px] text-sm">
        <thead>
          <tr className="border-b border-hairline">
            {["Attribute", "Raw Value", "Normalized Value", "UOM", "Confidence", "Validation"].map(
              (h) => (
                <th key={h} className="mono-label px-5 py-3 text-left font-normal">
                  {h}
                </th>
              ),
            )}
          </tr>
        </thead>
        <tbody>
          {items.map((a) => (
            <tr
              key={a.name}
              className="border-b border-hairline/70 transition-colors last:border-0 hover:bg-accent/40"
            >
              <td className="px-5 py-3.5 font-medium">{a.name}</td>
              <td className="px-5 py-3.5 font-mono text-xs text-muted-foreground">
                {a.raw || "—"}
              </td>
              <td className="px-5 py-3.5">
                <span className="font-mono text-xs text-foreground">{a.normalized || "—"}</span>
                {a.lov && a.normalized && (
                  <span className="ml-2 inline-flex items-center gap-1 font-mono text-[10px] text-success">
                    <ShieldCheck className="h-3 w-3" /> LOV
                  </span>
                )}
              </td>
              <td className="px-5 py-3.5 font-mono text-xs text-muted-foreground">
                {a.uom ?? "—"}
              </td>
              <td className="px-5 py-3.5">
                <ConfidenceMeter value={a.confidence} />
              </td>
              <td className="px-5 py-3.5">
                <StatusBadge status={a.status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function BackLink() {
  return (
    <Link
      to="/products"
      className="mb-5 inline-flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.14em] text-muted-foreground transition-colors hover:text-foreground"
    >
      <ArrowLeft className="h-3.5 w-3.5" /> Back to products
    </Link>
  );
}

function ProductDetail() {
  const { productId } = Route.useParams();
  const { product, source, error } = useProduct(productId);

  if (source === "loading") {
    return (
      <AppShell>
        <BackLink />
        <div className="flex items-center justify-center gap-2 py-24 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading product…
        </div>
      </AppShell>
    );
  }
  if (!product) {
    return (
      <AppShell>
        <BackLink />
        <div className="panel p-12 text-center">
          <p className="text-sm font-medium">Product not found</p>
          <p className="mt-1 text-xs text-muted-foreground">
            {error ?? "It may have been removed."}
          </p>
        </div>
      </AppShell>
    );
  }
  return <ProductView product={product} isSample={source === "sample"} />;
}

function ProductView({ product, isSample }: { product: LiveProduct; isSample: boolean }) {
  const grouped = (g: Attribute["group"]) => product.attributes.filter((a) => a.group === g);
  const live = product.live;

  return (
    <AppShell>
      <BackLink />
      {isSample && (
        <div className="mb-4">
          <SampleDataBadge />
        </div>
      )}

      <section className="panel relative overflow-hidden p-6 lg:p-8 animate-rise">
        <div
          className="pointer-events-none absolute -right-16 -top-24 h-56 w-56 rounded-full opacity-20 blur-3xl"
          style={{ background: "var(--gradient-brand)" }}
        />
        <div className="relative flex flex-wrap items-start justify-between gap-6">
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-3">
              <span className="grid h-10 w-10 place-items-center rounded-lg border border-hairline bg-surface-raised font-display text-sm font-bold">
                {product.brand.slice(0, 2).toUpperCase()}
              </span>
              <div>
                <p className="text-sm font-medium">{product.manufacturer}</p>
                <p className="font-mono text-[11px] text-muted-foreground">
                  Brand {product.brand} · MPN {product.mpn} · UNSPSC {product.unspsc}
                </p>
              </div>
            </div>
            <h1 className="mt-5 max-w-3xl text-2xl font-semibold leading-snug lg:text-[30px]">
              {product.title}
            </h1>
            <p className="mt-3 max-w-2xl text-sm leading-relaxed text-muted-foreground">
              {product.description}
            </p>
            <div className="mt-5 flex flex-wrap items-center gap-3">
              <StatusBadge status={product.status} />
              <span className="rounded-full border border-hairline px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.1em] text-muted-foreground">
                {product.category}
              </span>
              <span className="rounded-full border border-hairline px-2.5 py-0.5 font-mono text-[10px] tabular-nums text-muted-foreground">
                {product.completeAttributes}/{product.attributeCount} attributes
              </span>
            </div>
          </div>

          <div className="w-full max-w-[220px] rounded-xl border border-hairline bg-surface-raised p-5 text-center">
            <p className="mono-label">Overall Confidence</p>
            <p
              className="mt-3 font-display text-[44px] font-semibold leading-none tabular-nums"
              style={{
                color:
                  product.confidence >= 0.9
                    ? "var(--success)"
                    : product.confidence >= 0.75
                      ? "var(--warning)"
                      : "var(--danger)",
              }}
            >
              {Math.round(product.confidence * 100)}
              <span className="text-lg">%</span>
            </p>
            <div className="mt-4 h-1.5 overflow-hidden rounded-full bg-muted">
              <div
                className="h-full rounded-full transition-[width] duration-1000"
                style={{
                  width: `${product.confidence * 100}%`,
                  background: "var(--gradient-brand)",
                }}
              />
            </div>
            <p className="mt-3 text-[11px] leading-relaxed text-muted-foreground">
              Average model confidence across extracted attributes
            </p>
          </div>
        </div>
      </section>

      {live && <QualityPanel product={product} />}

      <Tabs defaultValue={live ? "before-after" : "classification"} className="mt-6">
        <TabsList className="flex h-auto w-full flex-wrap justify-start gap-1 rounded-xl border border-hairline bg-surface p-1">
          {(
            [
              ...(live ? [["before-after", "Before → After"]] : []),
              ["classification", "Classification"],
              ["attributes", "Attributes"],
              ["commerce", "Commerce Content"],
              ["evidence", "Evidence"],
              ["assets", "Digital Assets"],
            ] as [string, string][]
          ).map(([v, l]: [string, string]) => (
            <TabsTrigger
              key={v}
              value={v}
              className="rounded-lg px-4 py-2 text-xs data-[state=active]:bg-accent data-[state=active]:text-accent-foreground"
            >
              {l}
            </TabsTrigger>
          ))}
        </TabsList>

        {live && (
          <TabsContent value="before-after" className="mt-4">
            <BeforeAfter product={product} />
          </TabsContent>
        )}

        <TabsContent value="classification" className="mt-4">
          <div className="panel overflow-hidden">
            <AttributeTable items={grouped("classification")} />
          </div>
        </TabsContent>

        <TabsContent value="attributes" className="mt-4">
          <div className="panel overflow-hidden">
            <AttributeTable items={grouped("attributes")} />
          </div>
        </TabsContent>

        <TabsContent value="commerce" className="mt-4">
          <div className="panel overflow-hidden">
            <AttributeTable items={grouped("commerce")} />
          </div>
        </TabsContent>

        <TabsContent value="evidence" className="mt-4">
          <div className="grid gap-4 lg:grid-cols-2">
            {product.evidence.map((e) => (
              <article
                key={e.field + e.snippet}
                className="panel p-5 transition-colors hover:border-primary/30"
              >
                <div className="flex items-start justify-between gap-4">
                  <div>
                    <p className="mono-label">{e.field}</p>
                    <p className="mt-2 font-display text-lg font-semibold">{e.value}</p>
                  </div>
                  <div className="text-right">
                    <p className="mono-label">Confidence</p>
                    <p className="mt-1 font-mono text-lg tabular-nums text-foreground">
                      {Math.round(e.confidence * 100)}%
                    </p>
                  </div>
                </div>
                <p className="mt-4 font-mono text-[11px] uppercase tracking-[0.1em] text-muted-foreground">
                  Source
                </p>
                <p className="mt-1 text-sm">{e.source}</p>
                <blockquote className="mt-4 flex gap-2.5 rounded-lg border border-hairline bg-surface-raised p-3.5 text-sm italic text-muted-foreground">
                  <Quote className="h-3.5 w-3.5 shrink-0 text-primary" />
                  {e.snippet}
                </blockquote>
                {e.url && (
                  <a
                    href={e.url}
                    target="_blank"
                    rel="noreferrer"
                    className="mt-4 inline-flex items-center gap-2 rounded-lg border border-hairline px-3 py-1.5 text-xs transition-colors hover:border-primary/45"
                  >
                    View Source <ExternalLink className="h-3 w-3" />
                  </a>
                )}
              </article>
            ))}
            {product.evidence.length === 0 && (
              <p className="panel p-12 text-center text-sm text-muted-foreground">
                No supporting evidence captured for this record.
              </p>
            )}
          </div>
        </TabsContent>

        <TabsContent value="assets" className="mt-4">
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {product.assets.map((a) => (
              <article key={a.name} className="panel flex items-center gap-3 p-4">
                <span className="grid h-10 w-10 place-items-center rounded-lg border border-hairline bg-surface-raised">
                  {a.type.includes("image") || a.type.includes("Primary") ? (
                    <ImageIcon className="h-4 w-4 text-primary" />
                  ) : (
                    <FileText className="h-4 w-4 text-primary" />
                  )}
                </span>
                <div className="min-w-0">
                  <p className="truncate text-sm font-medium">{a.name}</p>
                  <p className="font-mono text-[10px] text-muted-foreground">
                    {a.type} · {a.size}
                  </p>
                </div>
              </article>
            ))}
            {product.assets.length === 0 && (
              <p className="panel col-span-full p-12 text-center text-sm text-muted-foreground">
                No digital assets linked. Media enrichment is pending for this record.
              </p>
            )}
          </div>
        </TabsContent>
      </Tabs>
    </AppShell>
  );
}

/** Quality summary: what the validator found and what a reviewer decided. */
function QualityPanel({ product }: { product: LiveProduct }) {
  const live = product.live!;
  const issues = [
    ...live.missingFields.map((f) => `Missing required field: ${f.replaceAll("_", " ")}`),
    ...live.warnings,
  ];
  if (!issues.length && !live.review) return null;
  return (
    <section className="mt-4 grid gap-4 lg:grid-cols-2">
      {issues.length > 0 && (
        <div className="panel p-5">
          <p className="mono-label flex items-center gap-2">
            <TriangleAlert className="h-3.5 w-3.5 text-warning" /> Why this was flagged
          </p>
          <ul className="mt-3 space-y-1.5 text-sm">
            {issues.map((i) => (
              <li key={i} className="text-muted-foreground">
                • {i}
              </li>
            ))}
          </ul>
        </div>
      )}
      {live.review && (
        <div className="panel p-5">
          <p className="mono-label flex items-center gap-2">
            <UserCheck className="h-3.5 w-3.5 text-primary" /> Human review
          </p>
          <p className="mt-3 text-sm">
            <span className="font-medium capitalize">{live.review.action}d</span>
            <span className="text-muted-foreground">
              {" "}
              on {new Date(live.review.reviewed_at).toLocaleString()} (was{" "}
              {live.review.previous_status?.replace("_", " ").toLowerCase() ?? "unknown"})
            </span>
          </p>
          {live.review.note && (
            <p className="mt-2 text-sm italic text-muted-foreground">“{live.review.note}”</p>
          )}
          {Object.keys(live.review.corrected_fields).length > 0 && (
            <p className="mt-2 font-mono text-[11px] text-muted-foreground">
              Corrected: {Object.keys(live.review.corrected_fields).join(", ").replaceAll("_", " ")}
            </p>
          )}
        </div>
      )}
    </section>
  );
}

/** The supplier row exactly as uploaded, next to the clean NEXORA record. */
function BeforeAfter({ product }: { product: LiveProduct }) {
  const live = product.live!;
  const raw = Object.entries(live.rawSource);
  const after: [string, string][] = [
    ["Manufacturer", product.manufacturer],
    ["Brand", product.brand],
    ["MPN", product.mpn],
    ["Product name", product.title],
    ...product.attributes.map((a): [string, string] => [a.name, a.normalized]),
  ];
  return (
    <div className="grid items-start gap-4 lg:grid-cols-[1fr_auto_1fr]">
      <div className="panel overflow-hidden">
        <div className="border-b border-hairline px-5 py-3">
          <p className="mono-label">Before · supplier row</p>
          <p className="mt-1 font-mono text-[11px] text-muted-foreground">
            {live.sourceFile ?? "upload"} · row {live.sourceRow ?? "?"}
          </p>
        </div>
        <dl className="divide-y divide-[var(--hairline)] text-sm">
          {raw.map(([k, v]) => (
            <div key={k} className="grid grid-cols-[40%_60%] gap-2 px-5 py-2.5">
              <dt className="font-mono text-[11px] text-muted-foreground">{k}</dt>
              <dd className={v == null || v === "" ? "italic text-muted-foreground/60" : ""}>
                {v == null || v === "" ? "empty" : String(v)}
              </dd>
            </div>
          ))}
        </dl>
      </div>
      <div className="hidden self-center lg:block">
        <ArrowRight className="h-5 w-5 text-primary" />
      </div>
      <div className="panel overflow-hidden">
        <div className="border-b border-hairline px-5 py-3">
          <p className="mono-label">After · NEXORA record</p>
          <p className="mt-1 font-mono text-[11px] text-muted-foreground">
            Gemini extraction + rule-based unit normalization
          </p>
        </div>
        <dl className="divide-y divide-[var(--hairline)] text-sm">
          {after.map(([k, v]) => (
            <div key={k} className="grid grid-cols-[40%_60%] gap-2 px-5 py-2.5">
              <dt className="font-mono text-[11px] text-muted-foreground">{k}</dt>
              <dd className={v === "—" ? "italic text-warning" : "font-medium"}>
                {v === "—" ? "missing" : v}
              </dd>
            </div>
          ))}
        </dl>
      </div>
    </div>
  );
}
