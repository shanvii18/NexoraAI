import { Link, useNavigate, useRouterState } from "@tanstack/react-router";
import { useEffect, useRef, useState } from "react";
import {
  Bell,
  Menu,
  Search,
  ChevronRight,
  Command,
  LogIn,
  LogOut,
  UserPlus,
  UserRound,
} from "lucide-react";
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
import { useStats } from "@/lib/live-data";
import { signOut, useAuthConfig, useSession } from "@/lib/auth";
import { SidebarContent } from "./Sidebar";

const labels: Record<string, string> = {
  "": "Dashboard",
  story: "Why NEXORA",
  ingestion: "Ingestion",
  products: "Products",
  review: "Review Queue",
  evaluation: "Evaluation",
  export: "Export",
  settings: "System",
  login: "Account",
};

/** Sign-in button, or the signed-in account menu: in the header on every page. */
function AccountButton() {
  const config = useAuthConfig();
  const session = useSession();
  if (!config?.auth_enabled) return null;
  if (!session) {
    return (
      <div className="flex items-center gap-2">
        {config.signup_enabled !== false && (
          <Link
            to="/login"
            search={{ mode: "signup" }}
            className="hidden h-9 items-center gap-1.5 rounded-lg border border-hairline px-3 text-sm font-medium transition-colors hover:border-primary/40 sm:flex"
          >
            <UserPlus className="h-4 w-4" /> Sign up
          </Link>
        )}
        <Link
          to="/login"
          search={{ mode: undefined }}
          className="flex h-9 items-center gap-1.5 rounded-lg bg-primary px-3 text-sm font-medium text-primary-foreground transition-opacity hover:opacity-90"
        >
          <LogIn className="h-4 w-4" /> Sign in
        </Link>
      </div>
    );
  }
  return (
    <DropdownMenu>
      <DropdownMenuTrigger
        aria-label="Your account"
        className="flex h-9 items-center gap-2 rounded-lg border border-hairline px-2.5 text-sm transition-colors hover:border-primary/40"
      >
        <UserRound className="h-4 w-4 text-primary" />
        <span className="hidden max-w-[140px] truncate sm:inline">{session.user.email}</span>
      </DropdownMenuTrigger>
      <DropdownMenuContent align="end" className="w-60">
        <DropdownMenuLabel className="font-normal">
          <span className="block truncate text-sm">{session.user.email}</span>
          <span className="text-xs capitalize text-muted-foreground">{session.user.role}</span>
        </DropdownMenuLabel>
        <DropdownMenuSeparator />
        <DropdownMenuItem onSelect={signOut} className="gap-2">
          <LogOut className="h-4 w-4" /> Sign out
        </DropdownMenuItem>
      </DropdownMenuContent>
    </DropdownMenu>
  );
}

function timeAgo(iso: string): string {
  const minutes = Math.round((Date.now() - new Date(iso).getTime()) / 60000);
  if (minutes < 1) return "now";
  if (minutes < 60) return `${minutes}m`;
  if (minutes < 1440) return `${Math.round(minutes / 60)}h`;
  return `${Math.round(minutes / 1440)}d`;
}

export function Header() {
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const navigate = useNavigate();
  const segments = pathname.split("/").filter(Boolean);
  const crumbs = segments.length ? segments : [""];
  const { stats } = useStats();
  const runs = stats?.recent_runs.slice(0, 5) ?? [];
  const [query, setQuery] = useState("");
  const searchRef = useRef<HTMLInputElement>(null);

  // ⌘K / Ctrl+K focuses the search box.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.metaKey || e.ctrlKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-hairline glass px-4 lg:px-7">
      <Sheet>
        <SheetTrigger
          aria-label="Open navigation"
          className="grid h-9 w-9 place-items-center rounded-lg border border-hairline lg:hidden"
        >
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
            <span className="max-w-[180px] truncate font-medium capitalize text-foreground">
              {labels[seg] ?? seg.replace(/-/g, " ")}
            </span>
          </span>
        ))}
      </nav>

      <div className="ml-auto flex items-center gap-2">
        <form
          className="group relative hidden md:block"
          onSubmit={(e) => {
            e.preventDefault();
            void navigate({ to: "/products", search: { q: query.trim() || undefined } });
          }}
        >
          <Search className="pointer-events-none absolute left-3 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-muted-foreground" />
          <input
            ref={searchRef}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search products, MPNs…"
            aria-label="Search products"
            className="h-9 w-56 rounded-lg border border-hairline bg-surface-raised pl-9 pr-14 text-sm outline-none transition-all duration-300 placeholder:text-muted-foreground focus:w-72 focus:border-primary/50 focus:glow-ring xl:w-72 xl:focus:w-96"
          />
          <span className="pointer-events-none absolute right-2.5 top-1/2 flex -translate-y-1/2 items-center gap-0.5 rounded border border-hairline px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
            <Command className="h-2.5 w-2.5" />K
          </span>
        </form>

        <DropdownMenu>
          <Tooltip>
            <TooltipTrigger asChild>
              <DropdownMenuTrigger
                aria-label="Recent activity"
                className="relative grid h-9 w-9 place-items-center rounded-lg border border-hairline transition-colors hover:border-primary/40"
              >
                <Bell className="h-4 w-4 text-muted-foreground" />
                {runs.length > 0 && (
                  <span className="absolute right-2 top-2 h-1.5 w-1.5 rounded-full bg-primary" />
                )}
              </DropdownMenuTrigger>
            </TooltipTrigger>
            <TooltipContent>Recent activity</TooltipContent>
          </Tooltip>
          <DropdownMenuContent align="end" className="w-80">
            <DropdownMenuLabel className="mono-label">Recent pipeline runs</DropdownMenuLabel>
            <DropdownMenuSeparator />
            {runs.map((r) => (
              <DropdownMenuItem key={r.run_id} asChild>
                <Link to="/" className="flex-col items-start gap-0.5 py-2.5">
                  <span className="flex w-full items-center justify-between text-sm font-medium">
                    <span className="truncate">{r.filename}</span>
                    <span className="font-mono text-[10px] text-muted-foreground">
                      {timeAgo(r.started_at)}
                    </span>
                  </span>
                  <span className="text-xs text-muted-foreground">
                    {r.total_rows} rows · {r.succeeded} succeeded · {r.failed} failed
                  </span>
                </Link>
              </DropdownMenuItem>
            ))}
            {runs.length === 0 && (
              <p className="px-2 py-4 text-center text-xs text-muted-foreground">
                No runs yet. Upload a catalogue to get started.
              </p>
            )}
          </DropdownMenuContent>
        </DropdownMenu>
        <AccountButton />
      </div>
    </header>
  );
}
