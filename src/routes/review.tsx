import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";
import { toast } from "sonner";
import { Check, Pencil, X, AlertTriangle, ClipboardCheck } from "lucide-react";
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
import { reviewQueue, type ReviewItem, type ValidationStatus } from "@/data/mock";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/review")({
  head: () => ({
    meta: [
      { title: "Review Queue — NEXORA" },
      {
        name: "description",
        content:
          "Human-in-the-loop review of low-confidence attributes with evidence, allowed values and one-click approve, edit or reject.",
      },
      { property: "og:title", content: "Review Queue — NEXORA" },
      {
        property: "og:description",
        content: "Resolve low-confidence attribute decisions with full provenance.",
      },
    ],
  }),
  component: ReviewPage,
});

const filters: { key: ValidationStatus | "all"; label: string }[] = [
  { key: "all", label: "All" },
  { key: "invalid", label: "Invalid" },
  { key: "needs_review", label: "Needs Review" },
  { key: "warning", label: "Warning" },
];

function ReviewPage() {
  const [items, setItems] = useState<ReviewItem[]>(reviewQueue);
  const [filter, setFilter] = useState<ValidationStatus | "all">("all");
  const [editing, setEditing] = useState<ReviewItem | null>(null);
  const [draft, setDraft] = useState("");

  const visible = items.filter((i) => filter === "all" || i.severity === filter);

  const resolve = (item: ReviewItem, action: string) => {
    setItems((prev) => prev.filter((i) => i.id !== item.id));
    toast.success(`${action} · ${item.field}`, { description: item.product });
  };

  return (
    <AppShell>
      <PageHeader
        sampleData
        eyebrow="Human in the loop"
        title="Review Queue"
        description="Attributes the pipeline could not auto-accept, surfaced with the exact reason, evidence and allowed values."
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

      {visible.length === 0 ? (
        <div className="panel px-6 py-20 text-center">
          <span className="mx-auto grid h-14 w-14 place-items-center rounded-2xl border border-hairline bg-surface-raised">
            <ClipboardCheck className="h-6 w-6 text-success" />
          </span>
          <h2 className="mt-4 text-lg font-semibold">Queue is clear</h2>
          <p className="mt-1.5 text-sm text-muted-foreground">
            Every flagged attribute has been resolved. New items appear as jobs complete.
          </p>
        </div>
      ) : (
        <div className="grid gap-4">
          {visible.map((item, i) => (
            <article
              key={item.id}
              className="panel overflow-hidden animate-rise"
              style={{ animationDelay: `${i * 50}ms` }}
            >
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-hairline px-5 py-3.5">
                <div className="flex items-center gap-3">
                  <StatusBadge status={item.severity} />
                  <span className="text-sm font-medium">{item.product}</span>
                  <span className="font-mono text-[11px] text-muted-foreground">{item.mpn}</span>
                </div>
                <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
                  {item.id}
                </span>
              </div>

              <div className="grid gap-5 px-5 py-5 lg:grid-cols-[1.15fr_1fr]">
                <div>
                  <p className="mono-label flex items-center gap-1.5">
                    <AlertTriangle className="h-3 w-3 text-warning" /> Why this needs review
                  </p>
                  <p className="mt-2 text-sm leading-relaxed">{item.reason}</p>
                  <div className="mt-4 rounded-lg border border-hairline bg-surface-raised p-3.5">
                    <p className="mono-label">Evidence</p>
                    <p className="mt-1.5 text-sm italic text-muted-foreground">{item.evidence}</p>
                  </div>
                </div>

                <dl className="grid grid-cols-2 gap-x-4 gap-y-3 rounded-lg border border-hairline p-4">
                  <div className="col-span-2">
                    <dt className="mono-label">Field</dt>
                    <dd className="mt-1 text-sm font-medium">{item.field}</dd>
                  </div>
                  <div>
                    <dt className="mono-label">AI Value</dt>
                    <dd className="mt-1 font-mono text-sm text-primary">{item.aiValue}</dd>
                  </div>
                  <div>
                    <dt className="mono-label">Confidence</dt>
                    <dd className="mt-1.5">
                      <ConfidenceMeter value={item.confidence} />
                    </dd>
                  </div>
                  <div className="col-span-2">
                    <dt className="mono-label">Expected / Allowed</dt>
                    <dd className="mt-1 font-mono text-xs text-muted-foreground">
                      {item.expected}
                    </dd>
                  </div>
                </dl>
              </div>

              <div className="flex flex-wrap gap-2 border-t border-hairline px-5 py-3.5">
                <button
                  onClick={() => resolve(item, "Approved")}
                  className="inline-flex items-center gap-2 rounded-lg border border-[color-mix(in_oklab,var(--success)_35%,transparent)] bg-[color-mix(in_oklab,var(--success)_10%,transparent)] px-3.5 py-2 text-xs font-medium text-success transition-colors hover:bg-[color-mix(in_oklab,var(--success)_18%,transparent)]"
                >
                  <Check className="h-3.5 w-3.5" /> Approve
                </button>
                <button
                  onClick={() => {
                    setEditing(item);
                    setDraft(item.aiValue);
                  }}
                  className="inline-flex items-center gap-2 rounded-lg border border-hairline px-3.5 py-2 text-xs font-medium transition-colors hover:border-primary/45"
                >
                  <Pencil className="h-3.5 w-3.5" /> Edit
                </button>
                <button
                  onClick={() => resolve(item, "Rejected")}
                  className="inline-flex items-center gap-2 rounded-lg border border-[color-mix(in_oklab,var(--danger)_35%,transparent)] px-3.5 py-2 text-xs font-medium text-danger transition-colors hover:bg-[color-mix(in_oklab,var(--danger)_12%,transparent)]"
                >
                  <X className="h-3.5 w-3.5" /> Reject
                </button>
              </div>
            </article>
          ))}
        </div>
      )}

      <Dialog open={!!editing} onOpenChange={(o) => !o && setEditing(null)}>
        <DialogContent>
          <DialogHeader>
            <DialogTitle>Edit {editing?.field}</DialogTitle>
            <DialogDescription>
              Overrides are written back as a human-verified value with 100% confidence.
            </DialogDescription>
          </DialogHeader>
          <div className="space-y-3">
            <label className="mono-label block">Normalized value</label>
            <input
              value={draft}
              onChange={(e) => setDraft(e.target.value)}
              className="h-10 w-full rounded-lg border border-hairline bg-surface-raised px-3 font-mono text-sm outline-none focus:border-primary/50"
            />
            <p className="font-mono text-[11px] text-muted-foreground">
              Allowed: {editing?.expected}
            </p>
          </div>
          <DialogFooter>
            <button
              onClick={() => setEditing(null)}
              className="rounded-lg border border-hairline px-4 py-2 text-sm transition-colors hover:border-primary/45"
            >
              Cancel
            </button>
            <button
              onClick={() => {
                if (editing) resolve(editing, "Saved override");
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
