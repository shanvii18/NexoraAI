import { createFileRoute, Link } from "@tanstack/react-router";
import {
  ArrowRight,
  Bot,
  Building2,
  CircleAlert,
  Download,
  FileSpreadsheet,
  Gavel,
  ShieldCheck,
  ShoppingCart,
  Sparkles,
  UserCheck,
  Wrench,
} from "lucide-react";
import { AppShell } from "@/components/layout/AppShell";

export const Route = createFileRoute("/story")({
  head: () => ({
    meta: [
      { title: "Why NEXORA — the problem it solves" },
      {
        name: "description",
        content:
          "Every supplier sends product data in a different shape. NEXORA turns messy supplier catalogues into clean, validated, commerce-ready product records.",
      },
      { property: "og:title", content: "Why NEXORA — the problem it solves" },
      {
        property: "og:description",
        content:
          "AI extracts, rules verify, humans decide: product data onboarding for industrial commerce.",
      },
    ],
  }),
  component: StoryPage,
});

// Real example: a row from public/samples/riverside_supply_catalogue.csv.
// The "after" units are what NEXORA's rule-based normalizer produces for these
// exact inputs (covered by backend/tests/validate_features.py).
const BEFORE_AFTER: { field: string; before: string; after: string; how: string }[] = [
  {
    field: "Mfr Part #",
    before: "AFT-CP-300",
    after: "MPN · AFT-CP-300",
    how: "Column mapping (rules)",
  },
  {
    field: "Brand Name",
    before: "Acme Fluidtech",
    after: "Brand · Acme Fluidtech",
    how: "Column mapping (rules)",
  },
  { field: "Voltage", before: "230V", after: "230 V", how: "Unit normalizer" },
  { field: "Power", before: "3 horsepower", after: "3 hp", how: "Unit normalizer" },
  { field: "Size", before: "2 in", after: "2 in", how: "Unit normalizer" },
  { field: "Pressure Rating", before: "10 bar", after: "10 bar", how: "Unit normalizer" },
  { field: "Weight", before: "24.5 kg", after: "24.5 kg", how: "Unit normalizer" },
];

const SAME_FACT = ["120 volts", "120V", "115 Volt", "120 VAC", "Rated voltage: 120 volts"];

const STEPS = [
  {
    icon: FileSpreadsheet,
    who: "Rules",
    title: "Ingest",
    text: "Check file type and size, parse CSV/XLSX, count rows, find empty columns and duplicates.",
  },
  {
    icon: Wrench,
    who: "Rules",
    title: "Map",
    text: "Match supplier headers ('Mfr Part #', 'MPN', 'Manufacturer Part Number') to one schema. Unclear headers are marked ambiguous, never guessed.",
  },
  {
    icon: Bot,
    who: "AI",
    title: "Extract",
    text: "Gemini reads each row and must answer in a strict JSON schema. Invalid output is rejected, not patched.",
  },
  {
    icon: ShieldCheck,
    who: "Rules",
    title: "Normalize & validate",
    text: "'3 horsepower' becomes '3 hp'. Units are checked against the attribute. Missing required fields are flagged.",
  },
  {
    icon: UserCheck,
    who: "Human",
    title: "Review",
    text: "Only flagged records reach a person, with the exact reason and the original supplier row as evidence.",
  },
  {
    icon: Download,
    who: "Rules",
    title: "Deliver",
    text: "Approved records export as a clean CSV or JSON, ready for a store, PIM or ERP.",
  },
];

const AUDIENCE = [
  {
    icon: Building2,
    title: "Industrial distributors",
    text: "Onboard products from many manufacturers into one consistent catalogue.",
  },
  {
    icon: ShoppingCart,
    title: "B2B marketplaces",
    text: "Accept seller spreadsheets without a data team cleaning every file by hand.",
  },
  {
    icon: Gavel,
    title: "Procurement teams",
    text: "Compare like with like: the same units and fields for every supplier's items.",
  },
];

function StoryPage() {
  return (
    <AppShell>
      {/* Hero */}
      <section className="relative overflow-hidden rounded-2xl border border-hairline bg-surface p-8 lg:p-12 animate-rise">
        <div className="pointer-events-none absolute inset-0 grid-backdrop opacity-70" />
        <div className="relative max-w-3xl">
          <p className="mono-label">Why NEXORA</p>
          <h1 className="mt-4 text-3xl font-semibold leading-tight lg:text-[44px]">
            Every supplier speaks a <span className="text-gradient-brand">different language.</span>
          </h1>
          <p className="mt-4 max-w-2xl text-[15px] leading-relaxed text-muted-foreground">
            A distributor selling pumps, valves and motors gets product data from dozens of
            suppliers, each in its own spreadsheet with its own columns, spellings and units. Before
            a single product can go online, someone has to clean it by hand. NEXORA automates that
            cleanup and keeps a human in charge of the hard cases.
          </p>
          <div className="mt-7 flex flex-wrap gap-3">
            <Link
              to="/ingestion"
              className="inline-flex items-center gap-2 rounded-lg px-5 py-2.5 text-sm font-medium text-primary-foreground transition-all hover:glow-ring"
              style={{ background: "var(--gradient-brand)" }}
            >
              Try it with a sample catalogue <ArrowRight className="h-4 w-4" />
            </Link>
            <a
              href="/samples/riverside_supply_catalogue.csv"
              download
              className="inline-flex items-center gap-2 rounded-lg border border-hairline bg-surface-raised px-5 py-2.5 text-sm font-medium transition-colors hover:border-primary/45"
            >
              <Download className="h-4 w-4" /> Download the messy sample
            </a>
          </div>
        </div>
      </section>

      {/* The problem */}
      <section className="mt-6 grid gap-4 lg:grid-cols-[1.1fr_1fr]">
        <div className="panel p-6">
          <p className="mono-label flex items-center gap-2">
            <CircleAlert className="h-3.5 w-3.5 text-warning" /> The problem
          </p>
          <h2 className="mt-3 text-xl font-semibold">One fact, five spellings</h2>
          <p className="mt-2 text-sm leading-relaxed text-muted-foreground">
            These all mean the same voltage. To a database they are five different values, so a
            buyer filtering for "120 V" misses most of them.
          </p>
          <div className="mt-4 flex flex-wrap gap-2">
            {SAME_FACT.map((v) => (
              <span
                key={v}
                className="rounded-md border border-hairline bg-surface-raised px-2.5 py-1 font-mono text-xs"
              >
                {v}
              </span>
            ))}
            <ArrowRight className="mx-1 h-4 w-4 self-center text-primary" />
            <span className="rounded-md border border-[color-mix(in_oklab,var(--success)_35%,transparent)] bg-[color-mix(in_oklab,var(--success)_10%,transparent)] px-2.5 py-1 font-mono text-xs text-success">
              120 V
            </span>
          </div>
          <ul className="mt-5 space-y-2 text-sm text-muted-foreground">
            <li>
              • <span className="text-foreground">Columns differ:</span> "MPN", "Mfr Part #" and
              "Manufacturer Part Number" all mean the same field.
            </li>
            <li>
              • <span className="text-foreground">Data is missing:</span> a row with no manufacturer
              cannot be sold safely.
            </li>
            <li>
              • <span className="text-foreground">Errors are costly:</span> a wrong spec online
              means wrong orders and returns.
            </li>
            <li>
              • <span className="text-foreground">Manual cleanup is slow:</span> products wait in a
              spreadsheet instead of being sold.
            </li>
          </ul>
        </div>

        <div className="panel p-6">
          <p className="mono-label">A day with NEXORA</p>
          <p className="mt-1 font-mono text-[10px] text-muted-foreground">Illustrative example</p>
          <ol className="mt-4 space-y-4 text-sm leading-relaxed">
            <li>
              <span className="font-medium">Monday, 9:00.</span>{" "}
              <span className="text-muted-foreground">
                Priya, a catalogue manager, receives a new supplier file: 14 rows, mixed units, one
                duplicate, two rows missing key fields.
              </span>
            </li>
            <li>
              <span className="font-medium">She uploads it.</span>{" "}
              <span className="text-muted-foreground">
                NEXORA maps the columns, extracts every attribute and normalizes the units.
              </span>
            </li>
            <li>
              <span className="font-medium">Most rows are ready.</span>{" "}
              <span className="text-muted-foreground">
                Clean records are marked VALID. The few problem rows go to the Review Queue, each
                with the exact reason and the original supplier row.
              </span>
            </li>
            <li>
              <span className="font-medium">She fixes only what matters.</span>{" "}
              <span className="text-muted-foreground">
                Priya fills in a missing manufacturer, approves, and exports a clean file for the
                store. Every decision is saved with an audit trail.
              </span>
            </li>
          </ol>
        </div>
      </section>

      {/* Before / after */}
      <section className="panel mt-4 overflow-hidden">
        <div className="border-b border-hairline px-6 py-4">
          <h2 className="text-sm font-semibold">
            Before → After: one real row from the sample catalogue
          </h2>
          <p className="mt-1 text-xs text-muted-foreground">
            Units on the right are what NEXORA's rule-based normalizer outputs for these exact
            inputs.
          </p>
        </div>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead>
              <tr className="border-b border-hairline">
                {["Supplier column", "Before (as received)", "After (NEXORA)", "Done by"].map(
                  (h) => (
                    <th key={h} className="mono-label px-6 py-2.5 text-left font-normal">
                      {h}
                    </th>
                  ),
                )}
              </tr>
            </thead>
            <tbody>
              {BEFORE_AFTER.map((r) => (
                <tr key={r.field} className="border-b border-hairline/70 last:border-0">
                  <td className="px-6 py-3 font-mono text-xs text-muted-foreground">{r.field}</td>
                  <td className="px-6 py-3 font-mono text-xs">{r.before}</td>
                  <td className="px-6 py-3 font-mono text-xs text-success">{r.after}</td>
                  <td className="px-6 py-3 text-xs text-muted-foreground">{r.how}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      {/* How it works */}
      <section className="mt-6">
        <div className="flex flex-wrap items-end justify-between gap-2">
          <div>
            <p className="mono-label">How it works</p>
            <h2 className="mt-2 text-xl font-semibold">
              AI extracts. Rules verify. Humans decide.
            </h2>
          </div>
          <p className="max-w-md text-xs text-muted-foreground">
            The language model only does what rules can't: reading free text. Everything that must
            be exact (units, required fields, final approval) is deterministic or human.
          </p>
        </div>
        <div className="mt-4 grid gap-3 md:grid-cols-2 xl:grid-cols-3">
          {STEPS.map((s, i) => (
            <article key={s.title} className="panel p-5">
              <div className="flex items-center justify-between">
                <span className="grid h-9 w-9 place-items-center rounded-lg border border-hairline bg-surface-raised">
                  <s.icon className="h-4 w-4 text-primary" />
                </span>
                <span className="font-mono text-[10px] uppercase tracking-[0.14em] text-muted-foreground">
                  0{i + 1} · {s.who}
                </span>
              </div>
              <h3 className="mt-4 text-sm font-semibold">{s.title}</h3>
              <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">{s.text}</p>
            </article>
          ))}
        </div>
      </section>

      {/* Who it's for */}
      <section className="mt-6 grid gap-3 md:grid-cols-3">
        {AUDIENCE.map((a) => (
          <article key={a.title} className="panel p-5">
            <a.icon className="h-5 w-5 text-primary" />
            <h3 className="mt-3 text-sm font-semibold">{a.title}</h3>
            <p className="mt-1.5 text-xs leading-relaxed text-muted-foreground">{a.text}</p>
          </article>
        ))}
      </section>

      <section className="panel mt-6 flex flex-wrap items-center justify-between gap-4 p-6">
        <div>
          <h2 className="flex items-center gap-2 text-base font-semibold">
            <Sparkles className="h-4 w-4 text-primary" /> See it on real data
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            Load the sample catalogue on the Ingestion page and watch it become clean records.
          </p>
        </div>
        <Link
          to="/ingestion"
          className="inline-flex items-center gap-2 rounded-lg px-5 py-2.5 text-sm font-medium text-primary-foreground transition-all hover:glow-ring"
          style={{ background: "var(--gradient-brand)" }}
        >
          Open Ingestion <ArrowRight className="h-4 w-4" />
        </Link>
      </section>
    </AppShell>
  );
}
