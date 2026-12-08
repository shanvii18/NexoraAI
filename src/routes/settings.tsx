import { createFileRoute } from "@tanstack/react-router";
import { useQuery } from "@tanstack/react-query";
import { Bot, Cpu, Database, Loader2, Ruler, ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";
import { AppShell, PageHeader } from "@/components/layout/AppShell";
import { API_BASE } from "@/lib/api";
import { useBackendStatus } from "@/hooks/use-backend-status";
import { cn } from "@/lib/utils";

export const Route = createFileRoute("/settings")({
  head: () => ({
    meta: [
      { title: "System — NEXORA" },
      {
        name: "description",
        content:
          "How this NEXORA backend is configured: AI model chain, limits, units and validation rules.",
      },
    ],
  }),
  component: SystemPage,
});

interface PublicConfig {
  app_version: string;
  gemini_configured: boolean;
  gemini_model_chain: string[];
  gemini_max_retries: number;
  database_connected: boolean;
  database_issue?: string | null;
  database_hint?: string | null;
  pipeline_concurrency: number;
  max_rows_per_run: number;
  max_upload_mb: number;
  required_fields: string[];
  supported_units: string[];
}

function Card({ icon, title, children }: { icon: ReactNode; title: string; children: ReactNode }) {
  return (
    <section className="panel p-5">
      <div className="flex items-center gap-2">
        {icon}
        <h2 className="text-sm font-medium">{title}</h2>
      </div>
      <div className="mt-4">{children}</div>
    </section>
  );
}

function Row({ label, value, ok }: { label: string; value: ReactNode; ok?: boolean }) {
  return (
    <div className="flex items-center justify-between gap-4 border-b border-hairline/60 py-2.5 text-sm last:border-0">
      <span className="text-muted-foreground">{label}</span>
      <span
        className={cn(
          "font-mono text-xs",
          ok === true && "text-success",
          ok === false && "text-warning",
        )}
      >
        {value}
      </span>
    </div>
  );
}

/**
 * Read-only view of the live backend configuration (GET /api/config).
 * Settings are changed through environment variables, not this page, so the
 * page never pretends to save anything.
 */
function SystemPage() {
  const backend = useBackendStatus();
  const query = useQuery({
    queryKey: ["config"],
    queryFn: async () => {
      const response = await fetch(`${API_BASE}/api/config`);
      if (!response.ok) throw new Error(`Request failed (${response.status})`);
      return (await response.json()) as PublicConfig;
    },
    enabled: backend === "online",
  });
  const config = query.data;

  return (
    <AppShell>
      <PageHeader
        eyebrow="Workspace / System"
        title="System"
        description="How this NEXORA backend is configured. Values come from the running API; change them with environment variables (see backend/.env.example)."
      />

      {backend !== "online" ? (
        <div className="panel p-8 text-center text-sm text-muted-foreground">
          {backend === "checking" ? (
            <span className="inline-flex items-center gap-2">
              <Loader2 className="h-4 w-4 animate-spin" /> Connecting to the backend…
            </span>
          ) : (
            "Backend not connected, so there is no configuration to show."
          )}
        </div>
      ) : !config ? (
        <div className="flex items-center justify-center gap-2 py-16 text-sm text-muted-foreground">
          {query.error ? (
            `Could not load configuration: ${query.error.message}`
          ) : (
            <>
              <Loader2 className="h-4 w-4 animate-spin" /> Loading configuration…
            </>
          )}
        </div>
      ) : (
        <div className="grid gap-3 xl:grid-cols-2">
          <Card icon={<Bot className="h-4 w-4 text-muted-foreground" />} title="AI extraction">
            <Row
              label="Gemini API key"
              value={config.gemini_configured ? "configured" : "missing"}
              ok={config.gemini_configured}
            />
            <Row label="Model chain (in order)" value={config.gemini_model_chain.join(" → ")} />
            <Row label="Retries per model" value={config.gemini_max_retries} />
            <p className="mt-3 text-xs text-muted-foreground">
              A retired model (404) is skipped at once; busy or rate-limited calls (429/503) retry
              with exponential backoff before moving to the next model.
            </p>
          </Card>

          <Card icon={<Database className="h-4 w-4 text-muted-foreground" />} title="Storage">
            <Row
              label="MongoDB"
              value={
                config.database_connected
                  ? "connected"
                  : `disconnected${config.database_issue ? ` (${config.database_issue})` : ""}`
              }
              ok={config.database_connected}
            />
            {!config.database_connected && config.database_hint ? (
              <p className="mt-2 rounded-lg border border-warning/30 bg-warning/5 p-3 text-xs text-warning">
                {config.database_hint}
              </p>
            ) : null}
            <Row label="API version" value={config.app_version} />
            <Row label="API base URL" value={API_BASE} />
          </Card>

          <Card icon={<Cpu className="h-4 w-4 text-muted-foreground" />} title="Pipeline limits">
            <Row label="Rows extracted in parallel" value={config.pipeline_concurrency} />
            <Row label="Max rows per run" value={config.max_rows_per_run} />
            <Row label="Max upload size" value={`${config.max_upload_mb} MB`} />
          </Card>

          <Card
            icon={<ShieldCheck className="h-4 w-4 text-muted-foreground" />}
            title="Validation rules"
          >
            <p className="text-xs text-muted-foreground">
              A record missing any of these goes to the review queue:
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              {config.required_fields.map((f) => (
                <span
                  key={f}
                  className="rounded-md border border-hairline px-2 py-1 font-mono text-[11px]"
                >
                  {f}
                </span>
              ))}
            </div>
          </Card>

          <Card icon={<Ruler className="h-4 w-4 text-muted-foreground" />} title="Supported units">
            <p className="text-xs text-muted-foreground">
              Canonical units the normalizer outputs. Anything else is kept as written and flagged.
            </p>
            <div className="mt-3 flex flex-wrap gap-1.5">
              {config.supported_units.map((u) => (
                <span
                  key={u}
                  className="rounded-md border border-hairline px-2 py-0.5 font-mono text-[11px]"
                >
                  {u}
                </span>
              ))}
            </div>
          </Card>
        </div>
      )}
    </AppShell>
  );
}
