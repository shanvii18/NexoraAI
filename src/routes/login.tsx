import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { Eye, EyeOff, KeyRound, Loader2, LogOut, UserPlus } from "lucide-react";
import { useState, type FormEvent } from "react";
import { AppShell, PageHeader } from "@/components/layout/AppShell";
import { signIn, signOut, signUp, useAuthConfig, useSession } from "@/lib/auth";
import { friendlyError } from "@/lib/api";
import { cn } from "@/lib/utils";

type Mode = "signin" | "signup";

export const Route = createFileRoute("/login")({
  validateSearch: (search: Record<string, unknown>): { mode?: Mode | undefined } => ({
    mode: search["mode"] === "signup" ? "signup" : undefined,
  }),
  head: () => ({
    meta: [
      { title: "Sign in — NEXORA" },
      {
        name: "description",
        content: "Sign in or create an account to run enrichment and review products.",
      },
    ],
  }),
  component: LoginPage,
});

const inputClass =
  "mt-1 w-full rounded-lg border border-hairline bg-transparent px-3 py-2 outline-none focus:border-primary/60";

/**
 * Sign in, or create an account. Reading the catalogue never needs an
 * account; running enrichment (which spends AI quota) and approving products do.
 */
function LoginPage() {
  const navigate = useNavigate();
  const config = useAuthConfig();
  const session = useSession();
  const search = Route.useSearch();
  const signupOpen = config?.signup_enabled !== false;
  const mode: Mode = search.mode === "signup" && signupOpen ? "signup" : "signin";
  const isSignup = mode === "signup";

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const mutation = useMutation({
    mutationFn: () => (isSignup ? signUp : signIn)(email.trim(), password),
    onSuccess: () => void navigate({ to: "/ingestion" }),
  });

  const switchTo = (next: Mode) => {
    mutation.reset();
    void navigate({ to: "/login", search: { mode: next === "signup" ? "signup" : undefined } });
  };

  const submit = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate();
  };

  return (
    <AppShell>
      <PageHeader
        eyebrow={isSignup ? "Workspace / Create account" : "Workspace / Sign in"}
        title={isSignup ? "Create your account" : "Welcome back"}
        description="Browsing and asking questions are open to everyone. Running enrichment and approving products need an account."
      />

      {config && !config.auth_enabled ? (
        <div className="panel max-w-md p-5 text-sm text-muted-foreground">
          This server runs without authentication, so every action is open and no sign-in is needed.
        </div>
      ) : session ? (
        <div className="panel max-w-md p-5 text-sm">
          Signed in as <span className="font-mono">{session.user.email}</span> ({session.user.role}
          ).
          <div className="mt-4 flex gap-2">
            <Link
              to="/ingestion"
              className="rounded-lg bg-primary px-3 py-2 text-xs font-medium text-primary-foreground"
            >
              Go to ingestion
            </Link>
            <button
              type="button"
              onClick={signOut}
              className="flex items-center gap-2 rounded-lg border border-hairline px-3 py-2 text-xs hover:border-primary/45"
            >
              <LogOut className="h-3.5 w-3.5" /> Sign out
            </button>
          </div>
        </div>
      ) : (
        <div className="panel max-w-md p-5">
          {signupOpen ? (
            <div
              role="tablist"
              aria-label="Sign in or create an account"
              className="mb-5 grid grid-cols-2 gap-1 rounded-lg border border-hairline p-1 text-sm"
            >
              {(
                [
                  ["signin", "I have an account"],
                  ["signup", "I'm new here"],
                ] as const
              ).map(([value, label]) => (
                <button
                  key={value}
                  type="button"
                  role="tab"
                  aria-selected={mode === value}
                  onClick={() => switchTo(value)}
                  className={cn(
                    "rounded-md px-3 py-2 font-medium transition-colors",
                    mode === value
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground",
                  )}
                >
                  {label}
                </button>
              ))}
            </div>
          ) : null}

          <form onSubmit={submit} className="space-y-4">
            <label className="block text-sm">
              <span className="text-muted-foreground">Email</span>
              <input
                type="email"
                autoComplete="email"
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className={inputClass}
                required
              />
            </label>
            <label className="block text-sm">
              <span className="text-muted-foreground">Password</span>
              <span className="relative block">
                <input
                  type={showPassword ? "text" : "password"}
                  autoComplete={isSignup ? "new-password" : "current-password"}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  minLength={isSignup ? 8 : undefined}
                  placeholder={isSignup ? "At least 8 characters" : ""}
                  className={cn(inputClass, "pr-10")}
                  required
                />
                <button
                  type="button"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  title={showPassword ? "Hide password" : "Show password"}
                  className="absolute right-2 top-1/2 mt-0.5 -translate-y-1/2 rounded p-1 text-muted-foreground hover:text-foreground"
                >
                  {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                </button>
              </span>
            </label>
            {mutation.error ? (
              <p className="text-sm text-warning">{friendlyError(mutation.error)}</p>
            ) : null}
            <button
              type="submit"
              disabled={mutation.isPending}
              className="flex w-full items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-50"
            >
              {mutation.isPending ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : isSignup ? (
                <UserPlus className="h-4 w-4" />
              ) : (
                <KeyRound className="h-4 w-4" />
              )}
              {isSignup ? "Create account" : "Sign in"}
            </button>
          </form>

          {signupOpen ? (
            <p className="mt-4 text-center text-sm text-muted-foreground">
              {isSignup ? "Already have an account? " : "New to NEXORA? "}
              <button
                type="button"
                onClick={() => switchTo(isSignup ? "signin" : "signup")}
                className="font-medium text-primary hover:underline"
              >
                {isSignup ? "Sign in" : "Create an account"}
              </button>
            </p>
          ) : null}

          {!isSignup && config?.demo_login ? (
            <div className="mt-4 rounded-lg border border-hairline p-3 text-xs text-muted-foreground">
              Just looking? Use the demo account:{" "}
              <span className="font-mono text-foreground">{config.demo_login.email}</span> /{" "}
              <span className="font-mono text-foreground">{config.demo_login.password}</span>
              <button
                type="button"
                onClick={() => {
                  setEmail(config.demo_login?.email ?? "");
                  setPassword(config.demo_login?.password ?? "");
                }}
                className="ml-2 underline hover:text-foreground"
              >
                fill in
              </button>
            </div>
          ) : null}
        </div>
      )}
    </AppShell>
  );
}
