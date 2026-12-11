import { createFileRoute, useNavigate } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { KeyRound, Loader2, LogOut } from "lucide-react";
import { useState, type FormEvent } from "react";
import { AppShell, PageHeader } from "@/components/layout/AppShell";
import { signIn, signOut, useAuthConfig, useSession } from "@/lib/auth";
import { friendlyError } from "@/lib/api";

export const Route = createFileRoute("/login")({
  head: () => ({
    meta: [
      { title: "Sign in — NEXORA" },
      { name: "description", content: "Sign in to run enrichment and review products." },
    ],
  }),
  component: LoginPage,
});

/**
 * Sign-in for reviewers and admins. Reading the catalogue never needs an
 * account; running enrichment (which spends AI quota) and approving products do.
 */
function LoginPage() {
  const navigate = useNavigate();
  const config = useAuthConfig();
  const session = useSession();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const mutation = useMutation({
    mutationFn: () => signIn(email.trim(), password),
    onSuccess: () => void navigate({ to: "/ingestion" }),
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate();
  };

  return (
    <AppShell>
      <PageHeader
        eyebrow="Workspace / Sign in"
        title="Sign in"
        description="Browsing and asking questions are open to everyone. Running enrichment and approving products need a reviewer account."
      />

      {config && !config.auth_enabled ? (
        <div className="panel max-w-md p-5 text-sm text-muted-foreground">
          This server runs without authentication, so every action is open and no sign-in is needed.
        </div>
      ) : session ? (
        <div className="panel max-w-md p-5 text-sm">
          Signed in as <span className="font-mono">{session.user.email}</span> ({session.user.role}
          ).
          <button
            type="button"
            onClick={signOut}
            className="mt-4 flex items-center gap-2 rounded-lg border border-hairline px-3 py-2 text-xs hover:border-primary/45"
          >
            <LogOut className="h-3.5 w-3.5" /> Sign out
          </button>
        </div>
      ) : (
        <form onSubmit={submit} className="panel max-w-md space-y-4 p-5">
          <label className="block text-sm">
            <span className="text-muted-foreground">Email</span>
            <input
              type="email"
              autoComplete="username"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="mt-1 w-full rounded-lg border border-hairline bg-transparent px-3 py-2 outline-none focus:border-primary/60"
              required
            />
          </label>
          <label className="block text-sm">
            <span className="text-muted-foreground">Password</span>
            <input
              type="password"
              autoComplete="current-password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="mt-1 w-full rounded-lg border border-hairline bg-transparent px-3 py-2 outline-none focus:border-primary/60"
              required
            />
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
            ) : (
              <KeyRound className="h-4 w-4" />
            )}
            Sign in
          </button>
          {config?.demo_login ? (
            <div className="rounded-lg border border-hairline p-3 text-xs text-muted-foreground">
              Public demo reviewer account:{" "}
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
        </form>
      )}
    </AppShell>
  );
}
