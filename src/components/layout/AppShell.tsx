import type { ReactNode } from "react";
import { SidebarContent } from "./Sidebar";
import { Header } from "./Header";

export function AppShell({ children }: { children: ReactNode }) {
  return (
    <div className="flex min-h-screen bg-background">
      <aside className="sticky top-0 hidden h-screen w-[264px] shrink-0 border-r border-sidebar-border lg:block">
        <SidebarContent />
      </aside>
      <div className="flex min-w-0 flex-1 flex-col">
        <Header />
        <main className="flex-1 px-4 py-6 lg:px-8 lg:py-8">{children}</main>
      </div>
    </div>
  );
}

/**
 * Small pill that marks a page as showing illustrative sample data rather
 * than records from the backend. Removed page by page as pages go live.
 */
export function SampleDataBadge() {
  return (
    <span
      title="This page shows illustrative sample data, not records processed by the backend."
      className="inline-flex items-center gap-1.5 rounded-full border border-[color-mix(in_oklab,var(--warning)_35%,transparent)] bg-[color-mix(in_oklab,var(--warning)_10%,transparent)] px-2.5 py-0.5 font-mono text-[10px] uppercase tracking-[0.1em] text-warning"
    >
      Sample data
    </span>
  );
}

export function PageHeader({
  eyebrow,
  title,
  description,
  actions,
  sampleData = false,
}: {
  eyebrow: string;
  title: string;
  description: string;
  actions?: ReactNode;
  /** Mark the page as showing sample (mock) data. */
  sampleData?: boolean;
}) {
  return (
    <div className="mb-7 flex flex-wrap items-end justify-between gap-4 animate-rise">
      <div>
        <div className="flex items-center gap-2">
          <p className="mono-label">{eyebrow}</p>
          {sampleData && <SampleDataBadge />}
        </div>
        <h1 className="mt-2 text-2xl font-semibold lg:text-[28px]">{title}</h1>
        <p className="mt-1.5 max-w-2xl text-sm text-muted-foreground">{description}</p>
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
}
