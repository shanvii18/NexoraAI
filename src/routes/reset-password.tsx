import { createFileRoute, Link, useNavigate } from "@tanstack/react-router";
import { useMutation } from "@tanstack/react-query";
import { KeyRound, Loader2, MailCheck, Send } from "lucide-react";
import { useState, type FormEvent } from "react";
import { AppShell, PageHeader } from "@/components/layout/AppShell";
import { PasswordInput } from "@/components/auth/PasswordInput";
import { requestPasswordReset, resetPassword } from "@/lib/auth";
import { friendlyError } from "@/lib/api";

export const Route = createFileRoute("/reset-password")({
  validateSearch: (search: Record<string, unknown>): { token?: string | undefined } => ({
    token: typeof search["token"] === "string" ? search["token"] : undefined,
  }),
  head: () => ({
    meta: [
      { title: "Reset password — NEXORA" },
      { name: "description", content: "Get a link by email to choose a new password." },
    ],
  }),
  component: ResetPasswordPage,
});

const inputClass =
  "mt-1 w-full rounded-lg border border-hairline bg-transparent px-3 py-2 outline-none focus:border-primary/60";
const buttonClass =
  "flex w-full items-center justify-center gap-2 rounded-lg bg-primary px-4 py-2 text-sm font-medium text-primary-foreground disabled:opacity-50";

/**
 * Two steps on one page: without a token, ask for the email and send a link;
 * with ?token= (from that email), choose a new password and sign in.
 */
function ResetPasswordPage() {
  const { token } = Route.useSearch();
  return (
    <AppShell>
      <PageHeader
        eyebrow="Workspace / Reset password"
        title={token ? "Choose a new password" : "Forgot your password?"}
        description={
          token
            ? "Pick a new password for your account. The link works once."
            : "Enter the email you signed up with and we'll send you a link to choose a new password."
        }
      />
      {token ? <NewPasswordForm token={token} /> : <RequestLinkForm />}
    </AppShell>
  );
}

function RequestLinkForm() {
  const [email, setEmail] = useState("");
  const mutation = useMutation({ mutationFn: () => requestPasswordReset(email.trim()) });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    mutation.mutate();
  };

  if (mutation.data) {
    return (
      <div className="panel max-w-md space-y-4 p-5 text-sm">
        <p className="flex items-start gap-2">
          <MailCheck className="mt-0.5 h-4 w-4 shrink-0 text-primary" />
          {mutation.data}
        </p>
        <p className="text-xs text-muted-foreground">
          The link works for 30 minutes. Didn't get it?{" "}
          <button type="button" onClick={() => mutation.reset()} className="underline">
            Send again
          </button>
        </p>
        <Link to="/login" className="inline-block text-primary hover:underline">
          Back to sign in
        </Link>
      </div>
    );
  }

  return (
    <form onSubmit={submit} className="panel max-w-md space-y-4 p-5">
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
      {mutation.error ? (
        <p className="text-sm text-warning">{friendlyError(mutation.error)}</p>
      ) : null}
      <button type="submit" disabled={mutation.isPending} className={buttonClass}>
        {mutation.isPending ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : (
          <Send className="h-4 w-4" />
        )}
        Send reset link
      </button>
      <p className="text-center text-sm text-muted-foreground">
        Remembered it?{" "}
        <Link to="/login" className="font-medium text-primary hover:underline">
          Sign in
        </Link>
      </p>
    </form>
  );
}

function NewPasswordForm({ token }: { token: string }) {
  const navigate = useNavigate();
  const [password, setPassword] = useState("");
  const [confirm, setConfirm] = useState("");
  const mismatch = confirm.length > 0 && confirm !== password;
  const mutation = useMutation({
    mutationFn: () => resetPassword(token, password),
    onSuccess: () => void navigate({ to: "/ingestion" }),
  });

  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (password !== confirm) return;
    mutation.mutate();
  };

  return (
    <form onSubmit={submit} className="panel max-w-md space-y-4 p-5">
      <label className="block text-sm">
        <span className="text-muted-foreground">New password</span>
        <PasswordInput
          autoComplete="new-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          minLength={8}
          placeholder="At least 8 characters"
          className={inputClass}
          required
        />
      </label>
      <label className="block text-sm">
        <span className="text-muted-foreground">Type it again</span>
        <PasswordInput
          autoComplete="new-password"
          value={confirm}
          onChange={(e) => setConfirm(e.target.value)}
          minLength={8}
          className={inputClass}
          required
        />
      </label>
      {mismatch ? <p className="text-sm text-warning">The two passwords don't match.</p> : null}
      {mutation.error ? (
        <p className="text-sm text-warning">
          {friendlyError(mutation.error)}{" "}
          <Link to="/reset-password" className="underline">
            Get a new link
          </Link>
        </p>
      ) : null}
      <button type="submit" disabled={mutation.isPending || mismatch} className={buttonClass}>
        {mutation.isPending ? (
          <Loader2 className="h-4 w-4 animate-spin" />
        ) : (
          <KeyRound className="h-4 w-4" />
        )}
        Save new password and sign in
      </button>
    </form>
  );
}
