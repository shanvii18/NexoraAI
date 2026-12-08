import { createFileRoute, Link } from "@tanstack/react-router";
import { useEffect, useMemo, useState } from "react";
import { ArrowUpDown, Search, SlidersHorizontal, Boxes, Loader2 } from "lucide-react";
import { AppShell, PageHeader } from "@/components/layout/AppShell";
import { StatusBadge, ConfidenceMeter } from "@/components/common/status";
import { type ValidationStatus } from "@/data/mock";
import { useCatalogue } from "@/lib/live-data";
import {
  DropdownMenu,
  DropdownMenuCheckboxItem,
  DropdownMenuContent,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";

export const Route = createFileRoute("/products/")({
  // ?q=… comes from the header search box.
  validateSearch: (search: Record<string, unknown>): { q?: string | undefined } => ({
    q: typeof search["q"] === "string" ? search["q"] : undefined,
  }),
  head: () => ({
    meta: [
      { title: "Products — NEXORA Product Intelligence" },
      {
        name: "description",
        content:
          "Search, filter and sort every enriched industrial product with confidence scores, validation state and attribute coverage.",
      },
      { property: "og:title", content: "Products — NEXORA Product Intelligence" },
      {
        property: "og:description",
        content: "A searchable catalogue of normalized, validated industrial products.",
      },
    ],
  }),
  component: ProductsPage,
});

const allStatuses: ValidationStatus[] = ["valid", "warning", "needs_review", "invalid"];
const PAGE_SIZE = 25;

function ProductsPage() {
  const { products, source, error } = useCatalogue();
  const { q } = Route.useSearch();
  const [query, setQuery] = useState(q ?? "");
  useEffect(() => setQuery(q ?? ""), [q]);
  const [statuses, setStatuses] = useState<ValidationStatus[]>(allStatuses);
  const [sortDesc, setSortDesc] = useState(true);
  const [page, setPage] = useState(0);

  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return products
      .filter(
        (p) =>
          statuses.includes(p.status) &&
          (!q || [p.title, p.manufacturer, p.mpn, p.category].join(" ").toLowerCase().includes(q)),
      )
      .sort((a, b) => (sortDesc ? b.confidence - a.confidence : a.confidence - b.confidence));
  }, [products, query, statuses, sortDesc]);

  useEffect(() => setPage(0), [query, statuses, sortDesc]);
  const pageCount = Math.max(1, Math.ceil(rows.length / PAGE_SIZE));
  const pageRows = rows.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);

  return (
    <AppShell>
      <PageHeader
        sampleData={source === "sample"}
        eyebrow="Catalogue"
        title="Products"
        description="Every record NEXORA has normalized, validated and enriched, with field-level provenance."
        actions={
          <>
            <div className="relative">
              <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
              <input
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Search title, MPN, manufacturer…"
                className="h-10 w-64 rounded-lg border border-hairline bg-surface pl-9 pr-3 text-sm outline-none transition-colors placeholder:text-muted-foreground focus:border-primary/50"
              />
            </div>
            <DropdownMenu>
              <DropdownMenuTrigger className="inline-flex h-10 items-center gap-2 rounded-lg border border-hairline bg-surface px-3.5 text-sm transition-colors hover:border-primary/45">
                <SlidersHorizontal className="h-3.5 w-3.5" />
                Filters
                <span className="font-mono text-[10px] text-muted-foreground">
                  {statuses.length}/4
                </span>
              </DropdownMenuTrigger>
              <DropdownMenuContent align="end" className="w-52">
                <DropdownMenuLabel className="mono-label">Validation status</DropdownMenuLabel>
                <DropdownMenuSeparator />
                {allStatuses.map((s) => (
                  <DropdownMenuCheckboxItem
                    key={s}
                    checked={statuses.includes(s)}
                    onCheckedChange={(v) =>
                      setStatuses((prev) => (v ? [...prev, s] : prev.filter((x) => x !== s)))
                    }
                    className="capitalize"
                  >
                    {s.replace("_", " ")}
                  </DropdownMenuCheckboxItem>
                ))}
              </DropdownMenuContent>
            </DropdownMenu>
          </>
        }
      />

      <section className="panel overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full min-w-[1040px] text-sm">
            <thead>
              <tr className="border-b border-hairline">
                {["Product", "Manufacturer", "MPN", "Category", "Attributes"].map((h) => (
                  <th key={h} className="mono-label px-5 py-3 text-left font-normal">
                    {h}
                  </th>
                ))}
                <th className="px-5 py-3 text-left font-normal">
                  <button
                    onClick={() => setSortDesc((v) => !v)}
                    className="mono-label inline-flex items-center gap-1 transition-colors hover:text-foreground"
                  >
                    Confidence <ArrowUpDown className="h-3 w-3" />
                  </button>
                </th>
                {["Validation", "Last Updated"].map((h) => (
                  <th key={h} className="mono-label px-5 py-3 text-left font-normal">
                    {h}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {pageRows.map((p) => (
                <tr
                  key={p.id}
                  className="group border-b border-hairline/70 transition-colors last:border-0 hover:bg-accent/40"
                >
                  <td className="max-w-[320px] px-5 py-3.5">
                    <Link
                      to="/products/$productId"
                      params={{ productId: p.id }}
                      className="block truncate font-medium transition-colors group-hover:text-primary"
                    >
                      {p.title}
                    </Link>
                    <span className="font-mono text-[10px] text-muted-foreground">{p.id}</span>
                  </td>
                  <td className="px-5 py-3.5 text-muted-foreground">{p.manufacturer}</td>
                  <td className="px-5 py-3.5 font-mono text-xs">{p.mpn}</td>
                  <td className="px-5 py-3.5 text-xs text-muted-foreground">{p.category}</td>
                  <td className="px-5 py-3.5">
                    <Tooltip>
                      <TooltipTrigger asChild>
                        <span className="rounded-md border border-hairline px-2 py-0.5 font-mono text-[11px] tabular-nums">
                          {p.completeAttributes}/{p.attributeCount}
                        </span>
                      </TooltipTrigger>
                      <TooltipContent>
                        {p.attributeCount - p.completeAttributes} attribute(s) incomplete
                      </TooltipContent>
                    </Tooltip>
                  </td>
                  <td className="px-5 py-3.5">
                    <ConfidenceMeter value={p.confidence} />
                  </td>
                  <td className="px-5 py-3.5">
                    <StatusBadge status={p.status} />
                  </td>
                  <td className="px-5 py-3.5 font-mono text-[11px] text-muted-foreground">
                    {p.updated
                      ? new Date(p.updated).toLocaleDateString(undefined, {
                          month: "short",
                          day: "numeric",
                        })
                      : "—"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        {source === "loading" && (
          <div className="flex items-center justify-center gap-2 px-5 py-16 text-sm text-muted-foreground">
            <Loader2 className="h-4 w-4 animate-spin" /> Loading products…
          </div>
        )}

        {error && (
          <p className="px-5 py-4 text-sm text-destructive">Could not load products: {error}</p>
        )}

        {source !== "loading" && !error && rows.length === 0 && (
          <div className="px-5 py-16 text-center">
            <Boxes className="mx-auto h-8 w-8 text-muted-foreground/50" />
            {products.length === 0 ? (
              <>
                <p className="mt-3 text-sm font-medium">No products yet</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  Run a catalogue through the pipeline — try the sample on the{" "}
                  <Link to="/ingestion" className="text-primary hover:underline">
                    Ingestion
                  </Link>{" "}
                  page.
                </p>
              </>
            ) : (
              <>
                <p className="mt-3 text-sm font-medium">No products match your filters</p>
                <p className="mt-1 text-xs text-muted-foreground">
                  Try a broader search term or re-enable validation states.
                </p>
              </>
            )}
          </div>
        )}

        <div className="flex items-center justify-between border-t border-hairline px-5 py-3">
          <p className="font-mono text-[11px] text-muted-foreground">
            {rows.length} of {products.length} records · page {page + 1} of {pageCount}
          </p>
          <div className="flex gap-1">
            <button
              onClick={() => setPage((p) => Math.max(0, p - 1))}
              disabled={page === 0}
              className="rounded-md border border-hairline px-2.5 py-1 text-xs text-muted-foreground transition-colors hover:border-primary/45 disabled:opacity-40"
            >
              Prev
            </button>
            <button
              onClick={() => setPage((p) => Math.min(pageCount - 1, p + 1))}
              disabled={page >= pageCount - 1}
              className="rounded-md border border-hairline px-2.5 py-1 text-xs text-muted-foreground transition-colors hover:border-primary/45 disabled:opacity-40"
            >
              Next
            </button>
          </div>
        </div>
      </section>
    </AppShell>
  );
}
