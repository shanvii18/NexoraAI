import { Link, useRouterState } from "@tanstack/react-router";
import {
  LayoutDashboard,
  UploadCloud,
  Boxes,
  ClipboardCheck,
  Gauge,
  Download,
  Settings,
  Moon,
  Sun,
  Lightbulb,
  Github,
  MessageSquareText,
  LogIn,
  LogOut,
} from "lucide-react";
import { NexoraLogo } from "@/components/brand/Logo";
import { useTheme } from "@/lib/theme";
import { cn } from "@/lib/utils";
import { useStats } from "@/lib/live-data";
import { signOut, useAuthConfig, useSession } from "@/lib/auth";

const REPO_URL = "https://github.com/shanvii18/NexoraAI";

export const navItems = [
  { to: "/story", label: "Why NEXORA", icon: Lightbulb },
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/ingestion", label: "Ingestion", icon: UploadCloud },
  { to: "/products", label: "Products", icon: Boxes },
  { to: "/review", label: "Review Queue", icon: ClipboardCheck },
  { to: "/ask", label: "Ask catalogue", icon: MessageSquareText },
  { to: "/evaluation", label: "Evaluation", icon: Gauge },
  { to: "/export", label: "Export", icon: Download },
  { to: "/settings", label: "System", icon: Settings },
] as const;

export function SidebarContent({ onNavigate }: { onNavigate?: () => void }) {
  const { theme, toggle } = useTheme();
  const pathname = useRouterState({ select: (s) => s.location.pathname });
  const { stats } = useStats();
  // Live count of records waiting for a human; hidden when unknown or zero.
  const pending = stats?.pending_review ?? 0;

  return (
    <div className="flex h-full flex-col bg-sidebar">
      <div className="flex h-16 items-center border-b border-sidebar-border px-5">
        <NexoraLogo />
      </div>

      <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-5">
        <p className="mono-label px-2 pb-2">Platform</p>
        {navItems.map((item) => {
          const active = item.to === "/" ? pathname === "/" : pathname.startsWith(item.to);
          const Icon = item.icon;
          return (
            <Link
              key={item.to}
              to={item.to}
              onClick={onNavigate}
              className={cn(
                "group relative flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition-all duration-200",
                active
                  ? "bg-sidebar-accent text-sidebar-accent-foreground"
                  : "text-muted-foreground hover:bg-sidebar-accent/60 hover:text-sidebar-foreground",
              )}
            >
              <span
                className={cn(
                  "absolute left-0 top-1/2 h-5 w-[2px] -translate-y-1/2 rounded-full transition-all duration-300",
                  active ? "opacity-100" : "opacity-0",
                )}
                style={{ background: "var(--gradient-brand)" }}
              />
              <Icon
                className={cn(
                  "h-[18px] w-[18px] transition-colors",
                  active ? "text-primary" : "text-muted-foreground group-hover:text-foreground",
                )}
              />
              <span className="flex-1 font-medium">{item.label}</span>
              {item.to === "/review" && pending > 0 && (
                <span className="rounded-full border border-hairline bg-surface-raised px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground">
                  {pending}
                </span>
              )}
            </Link>
          );
        })}
      </nav>

      <div className="space-y-3 border-t border-sidebar-border p-3">
        <SessionBox onNavigate={onNavigate} />
        <button
          onClick={toggle}
          className="flex w-full items-center justify-between rounded-lg border border-hairline bg-surface-raised px-3 py-2.5 text-sm transition-colors hover:border-primary/40"
        >
          <span className="flex items-center gap-2.5 text-muted-foreground">
            {theme === "dark" ? (
              <Moon className="h-[18px] w-[18px] text-primary" />
            ) : (
              <Sun className="h-[18px] w-[18px] text-primary" />
            )}
            <span className="font-medium text-foreground">
              {theme === "dark" ? "Dark" : "Light"} mode
            </span>
          </span>
          <span
            className={cn(
              "relative h-5 w-9 rounded-full border border-hairline transition-colors",
              theme === "dark" ? "bg-primary/25" : "bg-muted",
            )}
          >
            <span
              className={cn(
                "absolute top-1/2 h-3.5 w-3.5 -translate-y-1/2 rounded-full transition-all duration-300",
                theme === "dark" ? "left-[18px] bg-primary" : "left-[3px] bg-foreground/60",
              )}
            />
          </span>
        </button>

        <a
          href={REPO_URL}
          target="_blank"
          rel="noreferrer"
          className="flex items-center gap-3 rounded-lg px-2 py-2 transition-colors hover:bg-sidebar-accent/60"
        >
          <span className="grid h-9 w-9 place-items-center rounded-full border border-hairline bg-surface-raised">
            <Github className="h-4 w-4" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="truncate font-mono text-[10px] text-muted-foreground">Built by</p>
            <p className="truncate text-sm font-medium">Shanvi Verma</p>
          </div>
        </a>
      </div>
    </div>
  );
}

/** Who is signed in (only shown when the server requires sign-in). */
function SessionBox({ onNavigate }: { onNavigate?: (() => void) | undefined }) {
  const config = useAuthConfig();
  const session = useSession();
  if (!config?.auth_enabled) return null;
  if (!session) {
    return (
      <Link
        to="/login"
        onClick={onNavigate}
        className="flex items-center gap-2.5 rounded-lg border border-hairline px-3 py-2.5 text-sm text-muted-foreground transition-colors hover:border-primary/40 hover:text-foreground"
      >
        <LogIn className="h-[18px] w-[18px] text-primary" /> Sign in to review
      </Link>
    );
  }
  return (
    <div className="flex items-center justify-between gap-2 rounded-lg border border-hairline px-3 py-2 text-xs">
      <span className="min-w-0">
        <span className="block truncate font-mono">{session.user.email}</span>
        <span className="text-muted-foreground">{session.user.role}</span>
      </span>
      <button
        type="button"
        onClick={signOut}
        title="Sign out"
        className="rounded p-1 text-muted-foreground hover:text-foreground"
      >
        <LogOut className="h-4 w-4" />
      </button>
    </div>
  );
}
