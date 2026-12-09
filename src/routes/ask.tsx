import { createFileRoute, Link } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import {
  AlertTriangle,
  CheckCircle2,
  Filter,
  Loader2,
  MessageSquareText,
  Search,
} from "lucide-react";
import { useState, type FormEvent } from "react";
import { AppShell, PageHeader } from "@/components/layout/AppShell";
import { API_BASE } from "@/lib/api";
import { useBackendStatus } from "@/hooks/use-backend-status";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/ask")({
  head: () => ({
    meta: [
      { title: "Ask your catalogue — NEXORA" },
      {
        name: "description",
        content:
          "Ask questions about the enriched catalogue. Answers cite the products they come from.",
      },
    ],
  }),
  component: AskPage,
});

interface RetrievedProduct {
  id: string;
  title: string;
  score: number;
  keyword_rank: number | null;
  semantic_rank: number | null;
  part_number: string | null;
  brand: string | null;
  validation_status: string | null;
}

interface AskResponse {
  question: string;
  answer: string;
  found: boolean;
  grounded: boolean;
  citations: RetrievedProduct[];
  retrieved: RetrievedProduct[];
  filters: string[];
  ranking: string | null;
  search_mode: string;
  answered_by: string;
  attempts: number;
  removed_citations: string[];
  trace: string[];
  latency_ms: number;
  notice: string | null;
  catalogue_size: number;
}

const EXAMPLES = [
  "Which pumps weigh under 30 kg?",
  "Which motors are rated above 1 kW?",
  "What is the lightest motor?",
  "Do you have a stainless steel ball valve?",
  "I need a pump for a flooded basement",
  "Do you sell solar panels?",
];

async function askCatalogue(question: string): Promise<AskResponse> {
  if (!API_BASE) throw new Error("Backend not configured");
  const response = await fetch(`${API_BASE}/api/ask`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ question }),
  });
  const body = (await response.json().catch(() => ({}))) as Partial<AskResponse> & {
    detail?: string;
  };
  if (!response.ok) throw new Error(body.detail ?? `Request failed (${response.status})`);
  return body as AskResponse;
}

interface AgentResponse {
  question: string;
  answer: string;
  found: boolean;
  count: number | null;
  product_ids: string[];
  removed_ids: string[];
  tool_calls: { tool: string; args: Record<string, unknown>; ids_returned: string[] }[];
  steps: number;
  finished: boolean;
  model: string;
  latency_ms: number;
  products: { id: string; title: string; part_number: string | null; brand: string | null }[];
  notice: string | null;
}

const AGENT_EXAMPLES = [
  "How many products need human review, and which brand has the most of them?",
  "What is the validation status of the lightest pump?",
  "Which products are missing a manufacturer name?",
  "Compare the weights of the Orbit Drives motors",
];

async function askAgent(question: string): Promise<AgentResponse> {
  if (!API_BASE) throw new Error("Backend not configured");
  const response = await fetch(`${API_BASE}/api/agent`, {
    method: "POST",
    headers: { "content-type": "application/json" },
    body: JSON.stringify({ question }),
  });
  const body = (await response.json().catch(() => ({}))) as Partial<AgentResponse> & {
    detail?: string;
  };
  if (!response.ok) throw new Error(body.detail ?? `Request failed (${response.status})`);
  return body as AgentResponse;
}

/** The agent's answer plus every tool it called, in order. */
function AgentResultView({ result }: { result: AgentResponse }) {
  return (
    <div className="mt-6 grid gap-3 xl:grid-cols-[1.4fr_1fr]">
      <section className="panel p-5">
        <div className="flex items-center gap-2 text-sm font-medium">
          <MessageSquareText className="h-4 w-4 text-muted-foreground" /> Agent answer
          <span className="ml-auto text-xs text-muted-foreground">
            {result.finished ? `${result.steps} model steps` : "stopped before finishing"}
          </span>
        </div>
        <p className="mt-3 whitespace-pre-line text-sm leading-relaxed">{result.answer}</p>
        {result.count !== null ? (
          <p className="mt-2 font-mono text-xs text-muted-foreground">count = {result.count}</p>
        ) : null}
        {result.products.length > 0 ? (
          <div className="mt-4 grid gap-2">
            {result.products.map((p) => (
              <Link
                key={p.id}
                to="/products/$productId"
                params={{ productId: p.id }}
                className="rounded-lg border border-primary/40 bg-primary/5 px-3 py-2.5 text-sm hover:border-primary/60"
              >
                <span className="font-medium">{p.title}</span>
                <span className="mt-0.5 block font-mono text-xs text-muted-foreground">
                  {[p.part_number, p.brand].filter(Boolean).join(" · ") || p.id}
                </span>
              </Link>
            ))}
          </div>
        ) : null}
        {result.removed_ids.length > 0 ? (
          <p className="mt-3 text-xs text-warning">
            Removed {result.removed_ids.length} product id(s) no tool had returned.
          </p>
        ) : null}
        {result.notice ? <p className="mt-3 text-xs text-warning">Note: {result.notice}</p> : null}
        <p className="mt-4 font-mono text-[11px] text-muted-foreground">
          {result.model} · {(result.latency_ms / 1000).toFixed(1)} s
        </p>
      </section>
      <section className="panel p-5">
        <h2 className="text-sm font-medium">Tools the agent chose</h2>
        <ol className="mt-3 space-y-2 font-mono text-[11px] text-muted-foreground">
          {result.tool_calls.length === 0 ? <li>none</li> : null}
          {result.tool_calls.map((call, i) => (
            <li key={i} className="rounded border border-hairline p-2">
              {i + 1}. <span className="text-foreground">{call.tool}</span>(
              {JSON.stringify(call.args)}) → {call.ids_returned.length} product id(s)
            </li>
          ))}
        </ol>
      </section>
    </div>
  );
}

function ProductChip({ product, cited }: { product: RetrievedProduct; cited: boolean }) {
  return (
    <Link
      to="/products/$productId"
      params={{ productId: product.id }}
      className={cn(
        "flex items-start justify-between gap-3 rounded-lg border px-3 py-2.5 text-sm transition-colors hover:border-primary/45",
        cited ? "border-primary/40 bg-primary/5" : "border-hairline",
      )}
    >
      <span>
        <span className="font-medium">{product.title}</span>
        <span className="mt-0.5 block font-mono text-xs text-muted-foreground">
          {[product.part_number, product.brand].filter(Boolean).join(" · ") || product.id}
        </span>
      </span>
      <span className="shrink-0 text-right font-mono text-[11px] text-muted-foreground">
        {product.keyword_rank ? `kw #${product.keyword_rank}` : "kw –"}
        <br />
        {product.semantic_rank ? `sem #${product.semantic_rank}` : "sem –"}
      </span>
    </Link>
  );
}

/**
 * "Ask your catalogue": retrieval-augmented answers over stored products.
 * The backend (app/rag/agent.py) checks every citation against what was
 * retrieved, so each product named here links to a real record.
 */
function AskPage() {
  const backend = useBackendStatus();
  const [question, setQuestion] = useState("");
  const [mode, setMode] = useState<"rag" | "agent">("rag");
  const ragMutation = useMutation({ mutationFn: askCatalogue });
  const agentMutation = useMutation({ mutationFn: askAgent });
  const mutation = mode === "rag" ? ragMutation : agentMutation;
  const result = mode === "rag" ? ragMutation.data : undefined;
  const examples = mode === "rag" ? EXAMPLES : AGENT_EXAMPLES;
  const citedIds = new Set(result?.citations.map((c) => c.id));

  const submit = (event?: FormEvent, text?: string) => {
    event?.preventDefault();
    const value = (text ?? question).trim();
    if (value.length < 3) return;
    setQuestion(value);
    if (mode === "rag") ragMutation.mutate(value);
    else agentMutation.mutate(value);
  };

  return (
    <AppShell>
      <PageHeader
        eyebrow="Workspace / Ask"
        title="Ask your catalogue"
        description="Questions in plain English, answered only from your enriched products. Numbers like “under 30 kg” are checked by code, and every answer cites the products it used."
      />

      <div className="mb-3 inline-flex rounded-lg border border-hairline p-1 text-xs">
        {(
          [
            ["rag", "Quick answer (RAG)"],
            ["agent", "Agent (multi-step, uses tools)"],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            type="button"
            onClick={() => setMode(value)}
            className={cn(
              "rounded-md px-3 py-1.5 transition-colors",
              mode === value
                ? "bg-primary text-primary-foreground"
                : "text-muted-foreground hover:text-foreground",
            )}
          >
            {label}
          </button>
        ))}
      </div>

      <form onSubmit={submit} className="panel flex items-center gap-2 p-2">
        <Search className="ml-2 h-4 w-4 shrink-0 text-muted-foreground" />
        <input
          value={question}
          onChange={(e) => setQuestion(e.target.value)}
          placeholder="e.g. Which pumps weigh under 30 kg?"
          maxLength={500}
          className="min-w-0 flex-1 bg-transparent px-2 py-2 text-sm outline-none placeholder:text-muted-foreground"
          disabled={backend !== "online"}
        />
        <button
          type="submit"
          disabled={backend !== "online" || mutation.isPending || question.trim().length < 3}
          className="rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-50"
        >
          {mutation.isPending ? <Loader2 className="h-4 w-4 animate-spin" /> : "Ask"}
        </button>
      </form>

      <div className="mt-3 flex flex-wrap gap-2">
        {examples.map((example) => (
          <button
            key={example}
            type="button"
            onClick={() => submit(undefined, example)}
            disabled={backend !== "online" || mutation.isPending}
            className="rounded-full border border-hairline px-3 py-1 text-xs text-muted-foreground transition-colors hover:border-primary/45 hover:text-foreground disabled:opacity-50"
          >
            {example}
          </button>
        ))}
      </div>

      {backend === "offline" || backend === "not-configured" ? (
        <p className="mt-6 text-sm text-muted-foreground">
          The API is not connected, so questions cannot be answered here.
        </p>
      ) : null}

      {mutation.error ? (
        <div className="panel mt-6 flex items-start gap-2 p-4 text-sm text-warning">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" /> {mutation.error.message}
        </div>
      ) : null}

      {mode === "agent" && agentMutation.data ? (
        <AgentResultView result={agentMutation.data} />
      ) : null}

      {result ? (
        <div className="mt-6 grid gap-3 xl:grid-cols-[1.4fr_1fr]">
          <section className="panel p-5">
            <div className="flex items-center gap-2 text-sm font-medium">
              <MessageSquareText className="h-4 w-4 text-muted-foreground" /> Answer
              {result.found && result.grounded ? (
                <span className="ml-auto inline-flex items-center gap-1 text-xs text-success">
                  <CheckCircle2 className="h-3.5 w-3.5" /> grounded in {result.citations.length}{" "}
                  product{result.citations.length === 1 ? "" : "s"}
                </span>
              ) : !result.grounded ? (
                <span className="ml-auto text-xs text-warning">
                  not grounded: treat with caution
                </span>
              ) : (
                <span className="ml-auto text-xs text-muted-foreground">not in the catalogue</span>
              )}
            </div>
            <p className="mt-3 whitespace-pre-line text-sm leading-relaxed">{result.answer}</p>

            {result.filters.length > 0 || result.ranking ? (
              <div className="mt-4 flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                <Filter className="h-3.5 w-3.5" />
                {[...result.filters, ...(result.ranking ? [result.ranking] : [])].map((f) => (
                  <span key={f} className="rounded border border-hairline px-2 py-0.5 font-mono">
                    {f}
                  </span>
                ))}
              </div>
            ) : null}

            {result.citations.length > 0 ? (
              <div className="mt-4 grid gap-2">
                {result.citations.map((c) => (
                  <ProductChip key={c.id} product={c} cited />
                ))}
              </div>
            ) : null}

            {result.notice ? (
              <p className="mt-4 text-xs text-warning">Note: {result.notice}</p>
            ) : null}
            <p className="mt-4 font-mono text-[11px] text-muted-foreground">
              {result.answered_by} · {result.search_mode} search · {result.catalogue_size} products
              searched · {(result.latency_ms / 1000).toFixed(1)} s
            </p>
          </section>

          <section className="panel p-5">
            <h2 className="text-sm font-medium">How it was answered</h2>
            <ol className="mt-3 space-y-1.5 font-mono text-[11px] text-muted-foreground">
              {result.trace.map((step, i) => (
                <li key={i}>
                  {i + 1}. {step}
                </li>
              ))}
            </ol>
            <h3 className="mt-5 text-xs font-medium text-muted-foreground">
              Retrieved ({result.retrieved.length})
            </h3>
            <div className="mt-2 grid gap-2">
              {result.retrieved.map((r) => (
                <ProductChip key={r.id} product={r} cited={citedIds.has(r.id)} />
              ))}
            </div>
          </section>
        </div>
      ) : null}
    </AppShell>
  );
}
