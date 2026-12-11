import { createFileRoute, Link } from "@tanstack/react-router";
import { useMemo, useState } from "react";
import { toast } from "sonner";
import { Check, Pencil, X, AlertTriangle, ClipboardCheck, Loader2 } from "lucide-react";
import { AppShell, PageHeader } from "@/components/layout/AppShell";
import { StatusBadge, ConfidenceMeter } from "@/components/common/status";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";
import { reviewQueue, type ValidationStatus } from "@/data/mock";
import { useCatalogue, useReviewMutation, type LiveProduct } from "@/lib/live-data";
import { cn } from "@/lib/utils";
import { friendlyError } from "@/lib/api";
import { VocabularyPanel } from "@/components/review/VocabularyPanel";

export const Route = createFileRoute("/review")({
  head: () => ({
    meta: [
      { title: "Review Queue — NEXORA" },
      {
        name: "description",
        content:
          "Human-in-the-loop review of flagged products with the exact reason, source evidence and approve, edit or reject actions.",
      },
      { property: "og:title", content: "Review Queue — NEXORA" },
      {
        property: "og:description",
        content: "Resolve flagged product records with full provenance.",
      },
    ],
  }),
  component: ReviewPage,
});

/** One card in the queue, built from either a live product or a sample item. */
interface QueueCard {
  id: string;
  productId: string | null; // null for sample cards (nothing to save)
  product: string;
  mpn: string;
  severity: ValidationStatus;
  reasons: string[];
  confidence: number;
  evidence: string;
  identity: Record<EditableField, string>;
}

type EditableField =
  "manufacturer_name" | "brand_name" | "manufacturer_part_number" | "product_name";

const EDITABLE: { key: EditableField; label: string }[] = [
  { key: "manufacturer_name", label: "Manufacturer" },
  { key: "brand_name", label: "Brand" },
  { key: "manufacturer_part_number", label: "MPN" },
  { key: "product_name", label: "Product name" },
];

const filters: { key: ValidationStatus | "all"; label: string }[] = [
  { key: "all", label: "All" },
  { key: "needs_review", label: "Needs Review" },
  { key: "warning", label: "Warning" },
];

function blank(value: string): string {
  return value === "—" ? "" : value;
}

function fromLive(p: LiveProduct): QueueCard {
  const live = p.live!;
  const evidence = Object.entries(live.rawSource)
    .filter(([, v]) => v != null && v !== "")
    .map(([k, v]) => `${k}: ${String(v)}`)
    .join(" · ");
  return {
    id: p.id,
    productId: p.id,
    product: p.title,
    mpn: p.mpn,
    severity: p.status,
    reasons: [
      ...live.missingFields.map((f) => `Missing required field: ${f.replaceAll("_", " ")}`),
      ...live.warnings,
    ],
    confidence: p.confidence,
    evidence: evidence || "No source values captured.",
    identity: {
      manufacturer_name: blank(p.manufacturer),
      brand_name: blank(p.brand),
      manufacturer_part_number: blank(p.mpn),
      product_name: blank(p.title),
    },
  };
}

const sampleCards: QueueCard[] = reviewQueue.map((item) => ({
  id: item.id,
  productId: null,
  product: item.product,
  mpn: item.mpn,
  severity: item.severity,
  reasons: [
    `${item.field}: ${item.reason}`,
    `AI value "${item.aiValue}" · expected ${item.expected}`,
  ],
  confidence: item.confidence,
  evidence: item.evidence,
  identity: {
    manufacturer_name: "",
    brand_name: "",
    manufacturer_part_number: item.mpn,
    product_name: item.product,
  },
}));

function ReviewPage() {
  const { products, source, error } = useCatalogue();
  const review = useReviewMutation();
  const [filter, setFilter] = useState<ValidationStatus | "all">("all");
  const [editing, setEditing] = useState<QueueCard | null>(null);
  const [draft, setDraft] = useState<Record<EditableField, string> | null>(null);
  const [note, setNote] = useState("");

  const cards = useMemo<QueueCard[]>(() => {
    if (source === "sample") return sampleCards;
    return products
      .filter((p) => p.status === "needs_review" || p.status === "warning")
      .map(fromLive);
  }, [products, source]);

  const visible = cards.filter((c) => filter === "all" || c.severity === filter);

  const decide = (
    card: QueueCard,
    action: "approve" | "reject",
    corrections?: Record<string, string>,
    reviewNote?: string,
  ) => {
    if (!card.productId) {
      toast.info("Sample data — connect the backend to save review decisions.");
      return;
    }
    review.mutate(
      { id: card.productId, action, note: reviewNote, corrections },
      {
        onSuccess: () =>
          toast.success(`${action === "approve" ? "Approved" : "Rejected"} · ${card.mpn}`, {
            description: "Saved with an audit record.",
          }),
        onError: (err) => toast.error(`Could not save: ${friendlyError(err)}`),
      },
    );
  };

  return (
    <AppShell>
      <PageHeader
        sampleData={source === "sample"}
        eyebrow="Human in the loop"
        title="Review Queue"
        description="Records the pipeline could not auto-accept, with the exact reason and the supplier data behind them. Decisions are saved with an audit trail."
        actions={
          <div className="flex rounded-lg border border-hairline bg-surface p-1">
            {filters.map((f) => (
              <button
                key={f.key}
                onClick={() => setFilter(f.key)}
                className={cn(
                  "rounded-md px-3 py-1.5 text-xs transition-colors",
                  filter === f.key
                    ? "bg-accent text-accent-foreground"
                    : "text-muted-foreground hover:text-foreground",
                )}
              >
                {f.label}
              </button>
            ))}
          </div>
        }
      />

      {error && <p className="mb-4 text-sm text-destructive">Could not load the queue: {error}</p>}

      {source === "live" && <VocabularyPanel />}

      {source === "loading" ? (
        <div className="flex items-center justify-center gap-2 py-24 text-sm text-muted-foreground">
          <Loader2 className="h-4 w-4 animate-spin" /> Loading review queue…
        </div>
      ) : visible.length === 0 ? (
        <div className="panel px-6 py-20 text-center">
          <span className="mx-auto grid h-14 w-14 place-items-center rounded-2xl border border-hairline bg-surface-raised">
            <ClipboardCheck className="h-6 w-6 text-success" />
          </span>
          <h2 className="mt-4 text-lg font-semibold">Queue is clear</h2>
          <p className="mt-1.5 text-sm text-muted-foreground">
            Nothing needs review. Flagged records appear here after a{" "}
            <Link to="/ingestion" className="text-primary hover:underline">
              pipeline run
            </Link>
            .
          </p>
        </div>
      ) : (
        <div className="grid gap-4">
          {visible.map((card, i) => {
            const busy = review.isPending && review.variables?.id === card.productId;
            return (
              <article
                key={card.id}
                className="panel overflow-hidden animate-rise"
                style={{ animationDelay: `${i * 50}ms` }}
              >
                <div className="flex flex-wrap items-center justify-between gap-3 border-b border-hairline px-5 py-3.5">
                  <div className="flex min-w-0 items-center gap-3">
                    <StatusBadge status={card.severity} />
                    {card.productId ? (
                      <Link
                        to="/products/$productId"
                        params={{ productId: card.productId }}
                        className="truncate text-sm font-medium hover:text-primary"
                      >
                        {card.product}
                      </Link>
                    ) : (
                      <span className="truncate text-sm font-medium">{card.product}</span>
                    )}
                    <span className="font-mono text-[11px] text-muted-foreground">{card.mpn}</span>
                  </div>
                  <ConfidenceMeter value={card.confidence} />
                </div>

                <div className="grid gap-5 px-5 py-5 lg:grid-cols-[1.15fr_1fr]">
                  <div>
                    <p className="mono-label flex items-center gap-1.5">
                      <AlertTriangle className="h-3 w-3 text-warning" /> Why this needs review
                    </p>
                    <ul className="mt-2 space-y-1 text-sm leading-relaxed">
                      {card.reasons.map((r) => (
                        <li key={r}>• {r}</li>
                      ))}
                      {card.reasons.length === 0 && (
                        <li className="text-muted-foreground">Flagged by the validator.</li>
                      )}
                    </ul>
                  </div>
                  <div className="rounded-lg border border-hairline bg-surface-raised p-3.5">
                    <p className="mono-label">Evidence · supplier row</p>
                    <p className="mt-1.5 break-words font-mono text-[11px] leading-relaxed text-muted-foreground">
                      {card.evidence}
                    </p>
                  </div>
                </div>

                <div className="flex flex-wrap gap-2 border-t border-hairline px-5 py-3.5">
                  <button
                    disabled={busy}
                    onClick={() => decide(card, "approve")}
                    className="inline-flex items-center gap-2 rounded-lg border border-[color-mix(in_oklab,var(--success)_35%,transparent)] bg-[color-mix(in_oklab,var(--success)_10%,transparent)] px-3.5 py-2 text-xs font-medium text-success transition-colors hover:bg-[color-mix(in_oklab,var(--success)_18%,transparent)] disabled:opacity-50"
                  >
                    {busy ? (
                      <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    ) : (
                      <Check className="h-3.5 w-3.5" />
                    )}
                    Approve
                  </button>
                  <button
                    disabled={busy}
                    onClick={() => {
                      setEditing(card);
                      setDraft({ ...card.identity });
                      setNote("");
                    }}
                    className="inline-flex items-center gap-2 rounded-lg border border-hairline px-3.5 py-2 text-xs font-medium transition-colors hover:border-primary/45 disabled:opacity-50"
                  >
                    <Pencil className="h-3.5 w-3.5" /> Edit & approve
                  </button>
                  <button
                    disabled={busy}
                    onClick={() => decide(card, "reject")}
                    className="inline-flex items-center gap-2 rounded-lg border border-[color-mix(in_oklab,var(--danger)_35%,transparent)] px-3.5 py-2 text-xs font-medium text-danger transition-colors hover:bg-[color-mix(in_oklab,var(--danger)_12%,transparent)] disabled:opacity-50"
                  >
                    <X className="h-3.5 w-3.5" /> Reject
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}

      <Dialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Correct and approve</DialogTitle>
            <DialogDescription>
              Fill in or fix identity fields. Changed fields are recorded in the audit trail.
            </DialogDescription>
          </DialogHeader>
          {draft && (
            <div className="space-y-3">
              {EDITABLE.map((f) => (
                <label key={f.key} className="block">
                  <span className="mono-label">{f.label}</span>
                  <input
                    value={draft[f.key]}
                    onChange={(e) => setDraft({ ...draft, [f.key]: e.target.value })}
                    className="mt-1 h-10 w-full rounded-lg border border-hairline bg-surface-raised px-3 text-sm outline-none focus:border-primary/50"
                  />
                </label>
              ))}
              <label className="block">
                <span className="mono-label">Note (optional)</span>
                <input
                  value={note}
                  onChange={(e) => setNote(e.target.value)}
                  placeholder="e.g. confirmed with supplier"
                  className="mt-1 h-10 w-full rounded-lg border border-hairline bg-surface-raised px-3 text-sm outline-none focus:border-primary/50"
                />
              </label>
            </div>
          )}
          <DialogFooter>
            <button
              onClick={() => setEditing(null)}
              className="rounded-lg border border-hairline px-4 py-2 text-sm transition-colors hover:border-primary/45"
            >
              Cancel
            </button>
            <button
              onClick={() => {
                if (editing && draft) {
                  const changed = Object.fromEntries(
                    Object.entries(draft).filter(
                      ([k, v]) => v.trim() && v !== editing.identity[k as EditableField],
                    ),
                  );
                  decide(editing, "approve", changed, note || undefined);
                }
                setEditing(null);
              }}
              className="rounded-lg px-4 py-2 text-sm font-medium text-primary-foreground transition-all hover:glow-ring"
              style={{ background: "var(--gradient-brand)" }}
            >
              Save & approve
            </button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </AppShell>
  );
}
