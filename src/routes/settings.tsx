import { createFileRoute } from "@tanstack/react-router";
import { useState } from "react";
import { toast } from "sonner";
import { Building2, SlidersHorizontal, KeyRound, Users } from "lucide-react";
import { AppShell, PageHeader } from "@/components/layout/AppShell";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Switch } from "@/components/ui/switch";
import { Slider } from "@/components/ui/slider";

export const Route = createFileRoute("/settings")({
  head: () => ({
    meta: [
      { title: "Workspace Settings — NEXORA" },
      {
        name: "description",
        content:
          "Configure workspace identity, enrichment thresholds, validation strictness, API access and team members for NEXORA.",
      },
      { property: "og:title", content: "Workspace Settings — NEXORA" },
      {
        property: "og:description",
        content: "Tune enrichment thresholds, validation rules and API access.",
      },
      { property: "og:type", content: "website" },
      { name: "twitter:card", content: "summary_large_image" },
    ],
  }),
  component: SettingsPage,
});

const team = [
  { name: "Shanvi Rao", email: "shanvi@nexora.ai", role: "Owner" },
  { name: "Marcus Feld", email: "marcus@nexora.ai", role: "Data Engineer" },
  { name: "Priya Nair", email: "priya@nexora.ai", role: "Taxonomist" },
  { name: "Tomas Bergh", email: "tomas@nexora.ai", role: "Reviewer" },
];

function SettingsPage() {
  const [threshold, setThreshold] = useState<number[]>([85]);
  const [strict, setStrict] = useState(true);
  const [autoPublish, setAutoPublish] = useState(false);

  return (
    <AppShell>
      <PageHeader
        eyebrow="Workspace / Settings"
        title="Workspace settings"
        description="Control how NEXORA classifies, validates and publishes product intelligence for your organisation."
        actions={
          <Button onClick={() => toast.success("Settings saved")}>Save changes</Button>
        }
      />

      <div className="grid gap-3 xl:grid-cols-2">
        <section className="panel p-5">
          <div className="flex items-center gap-2">
            <Building2 className="h-4 w-4 text-muted-foreground" />
            <h2 className="text-sm font-medium">Organisation</h2>
          </div>
          <div className="mt-4 space-y-4">
            <div className="space-y-1.5">
              <Label htmlFor="org">Workspace name</Label>
              <Input id="org" defaultValue="Nexora Industrial Commerce" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="tax">Primary taxonomy</Label>
              <Input id="tax" defaultValue="UNSPSC v26.0801" />
            </div>
            <div className="space-y-1.5">
              <Label htmlFor="uom">Default unit system</Label>
              <Input id="uom" defaultValue="Metric (SI) with imperial fallback" />
            </div>
          </div>
        </section>

        <section className="panel p-5">
          <div className="flex items-center gap-2">
            <SlidersHorizontal className="h-4 w-4 text-muted-foreground" />
            <h2 className="text-sm font-medium">Enrichment thresholds</h2>
          </div>
          <div className="mt-5 space-y-6">
            <div>
              <div className="flex items-center justify-between">
                <Label>Auto-accept confidence</Label>
                <span className="font-mono text-sm">{threshold[0]}%</span>
              </div>
              <Slider
                className="mt-3"
                value={threshold}
                onValueChange={setThreshold}
                min={50}
                max={99}
                step={1}
              />
              <p className="mt-2 text-xs text-muted-foreground">
                Attributes below this score are routed to the review queue.
              </p>
            </div>
            <div className="flex items-center justify-between gap-4">
              <div>
                <Label>Strict LOV enforcement</Label>
                <p className="mt-1 text-xs text-muted-foreground">
                  Reject values outside the allowed list instead of flagging.
                </p>
              </div>
              <Switch checked={strict} onCheckedChange={setStrict} />
            </div>
            <div className="flex items-center justify-between gap-4">
              <div>
                <Label>Auto-publish validated records</Label>
                <p className="mt-1 text-xs text-muted-foreground">
                  Push fully valid products to channels without manual sign-off.
                </p>
              </div>
              <Switch checked={autoPublish} onCheckedChange={setAutoPublish} />
            </div>
          </div>
        </section>

        <section className="panel p-5">
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-muted-foreground" />
            <h2 className="text-sm font-medium">API access</h2>
          </div>
          <div className="mt-4 space-y-3">
            <div className="rounded-lg border border-hairline bg-surface px-4 py-3">
              <p className="mono-label">Production key</p>
              <p className="mt-2 font-mono text-xs">nxa_live_••••••••••••••••4f21</p>
            </div>
            <div className="rounded-lg border border-hairline bg-surface px-4 py-3">
              <p className="mono-label">Sandbox key</p>
              <p className="mt-2 font-mono text-xs">nxa_test_••••••••••••••••90ac</p>
            </div>
            <Button variant="outline" onClick={() => toast.info("A new key would be issued")}>
              Rotate keys
            </Button>
          </div>
        </section>

        <section className="panel overflow-hidden">
          <div className="flex items-center gap-2 border-b border-hairline px-5 py-4">
            <Users className="h-4 w-4 text-muted-foreground" />
            <h2 className="text-sm font-medium">Team</h2>
          </div>
          <table className="w-full text-sm">
            <tbody>
              {team.map((m) => (
                <tr key={m.email} className="border-b border-hairline/60 last:border-0">
                  <td className="px-5 py-3.5">
                    <p className="font-medium">{m.name}</p>
                    <p className="font-mono text-xs text-muted-foreground">{m.email}</p>
                  </td>
                  <td className="px-5 py-3.5 text-right">
                    <span className="mono-label rounded-md border border-hairline px-2 py-1">
                      {m.role}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
    </AppShell>
  );
}
