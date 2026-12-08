import { Link, useRouterState } from "@tanstack/react-router";
import { Bell, Menu, Search, ChevronRight, Command } from "lucide-react";
import { Sheet, SheetContent, SheetTrigger, SheetTitle } from "@/components/ui/sheet";
import {
  DropdownMenu,
  DropdownMenuContent,
  DropdownMenuItem,
  DropdownMenuLabel,
  DropdownMenuSeparator,
  DropdownMenuTrigger,
} from "@/components/ui/dropdown-menu";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { SidebarContent } from "./Sidebar";

const labels: Record<string, string> = {
  "": "Dashboard",
  ingestion: "Ingestion",
  products: "Products",
  review: "Review Queue",
  evaluation: "Evaluation",
  export: "Export",
  settings: "Settings",
};

const notifications = [
  { title: "Job 4821 completed", detail: "12,480 rows · 98.2% commerce ready", time: "12m" },
  {
    title: "5 attributes need review",
    detail: "Confidence below auto-accept threshold",
    time: "38m",
  },
  { title: "Evaluation run v1.0 published", detail: "F1 95.1 · +1.8 vs v0.9", time: "2h" },
];

export function Header() {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const segments = pathname.split("/").filter(Boolean);
  const crumbs = segments.length ? segments : [""];

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-hairline glass px-4 lg:px-7">
      <Sheet>
        <SheetTrigger className="grid h-9 w-9 place-items-center rounded-lg border border-hairline lg:hidden">
          <Menu className="h-4 w-4" />
        </SheetTrigger>
        <SheetContent side="left" className="w-[272px] p-0">
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <SidebarContent />
        </SheetContent>
      </Sheet>

      <nav className="hidden items-center gap-1.5 text-sm sm:flex">
        <Link
          to="/"
          className="font-mono text-xs uppercase tracking-[0.14em] text-muted-foreground transition-colors hover:text-foreground"
        >
          Nexora
        </Link>
        {crumbs.map((seg, i) => (
          <span key={i} className="flex items-center gap-1.5">
            <ChevronRight className="h-3.5 w-3.5 text-muted-foreground/60" />
            <span className="font-medium capitalize text-foreground">
              {labels[seg] ?? seg.replace(/-/g, " ")}
            </span>
          </span>
        ))}
      </nav>

      <div className="ml-auto flex items-center gap-2">
        <div className="group relative hidden md:block">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
          <input
            placeholder="Search products, MPNs, jobs…"
            className="h-9 w-56 rounded-lg border border-hairline bg-surface-raised pl-9 pr-14 text-sm outline-none transition-all duration-300 placeholder:text-muted-foreground focus:w-72 focus:border-primary/50 focus:glow-ring xl:w-72 xl:focus:w-96"
          />
          <span className="pointer-events-none absolute right-2.5 top-1/2 flex -translate-y-1/2 items-center gap-0.5 rounded border border-hairline px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
            <Command className="h-2.5 w-2.5" />K
          </span>
        </div>

        <DropdownMenu>
          <Tooltip>
            <TooltipTrigger asChild>
              <DropdownMenuTrigger className="relative grid h-9 w-9 place-items-center rounded-lg border border-hairline transition-colors hover:border-primary/40">
                <Bell className="h-4 w-4 text-muted-foreground" />
                <span className="absolute right-2 top-2 h-1.5 w-1.5 animate-pulse-dot rounded-full bg-primary" />
              </DropdownMenuTrigger>
            </TooltipTrigger>
            <TooltipContent>Notifications</TooltipContent>
          </Tooltip>
          <DropdownMenuContent align="end" className="w-80">
            <DropdownMenuLabel className="mono-label">Notifications</DropdownMenuLabel>
            <DropdownMenuSeparator />
            {notifications.map((n) => (
              <DropdownMenuItem key={n.title} className="flex-col items-start gap-0.5 py-2.5">
                <span className="flex w-full items-center justify-between text-sm font-medium">
                  {n.title}
                  <span className="font-mono text-[10px] text-muted-foreground">{n.time}</span>
                </span>
                <span className="text-xs text-muted-foreground">{n.detail}</span>
              </DropdownMenuItem>
            ))}
          </DropdownMenuContent>
        </DropdownMenu>

        <DropdownMenu>
          <DropdownMenuTrigger
            className="grid h-9 w-9 place-items-center rounded-full font-mono text-xs font-semibold text-primary-foreground transition-transform hover:scale-105"
            style={{ background: "var(--gradient-brand)" }}
          >
            SR
          </DropdownMenuTrigger>
          <DropdownMenuContent align="end" className="w-56">
            <DropdownMenuLabel>
              <p className="text-sm">Shanvi Verma</p>
              <p className="font-mono text-[10px] text-muted-foreground">
                shanviofficial@gmail.com
              </p>
            </DropdownMenuLabel>
            <DropdownMenuSeparator />
            <DropdownMenuItem>Profile</DropdownMenuItem>
            <DropdownMenuItem asChild>
              <Link to="/settings">Workspace settings</Link>
            </DropdownMenuItem>
            <DropdownMenuItem>API keys</DropdownMenuItem>
            <DropdownMenuSeparator />
            <DropdownMenuItem>Sign out</DropdownMenuItem>
          </DropdownMenuContent>
        </DropdownMenu>
      </div>
    </header>
  );
}
