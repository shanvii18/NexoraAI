import { useEffect, useState } from "react";
import { API_BASE, checkBackendHealth } from "@/lib/api";

export type BackendStatus = "checking" | "online" | "offline" | "not-configured";

/**
 * How long production builds keep trying before declaring the API offline.
 * Render's free plan sleeps after 15 idle minutes and a cold start can take
 * 1-2 minutes, so one 75 s request was not always enough.
 */
const WAKE_DEADLINE_MS = 150_000;
const ATTEMPT_TIMEOUT_MS = 30_000;
const RETRY_PAUSE_MS = 3_000;

const sleep = (ms: number) => new Promise<void>((resolve) => setTimeout(resolve, ms));

/**
 * Ping /health until it answers or the deadline passes. Local dev tries once
 * (a stopped local server should be reported at once, not after minutes).
 */
async function waitForBackend(): Promise<boolean> {
  if (import.meta.env.DEV) return checkBackendHealth();
  const deadline = Date.now() + WAKE_DEADLINE_MS;
  while (Date.now() < deadline) {
    const remaining = deadline - Date.now();
    if (await checkBackendHealth(Math.min(ATTEMPT_TIMEOUT_MS, remaining))) return true;
    await sleep(RETRY_PAUSE_MS);
  }
  return false;
}

/** How often to re-check quietly while the API is not answering. */
const OFFLINE_RETRY_MS = 20_000;

// One wait per page load, shared by every component that asks.
let pending: Promise<boolean> | null = null;

function sharedHealthCheck(): Promise<boolean> {
  pending ??= waitForBackend();
  return pending;
}

/** Re-run the health check (e.g. after the user clicks "Retry"). */
export function resetBackendStatus(): void {
  pending = null;
}

/**
 * Report whether the FastAPI backend is reachable.
 *
 * "not-configured" means this build has no VITE_API_BASE, so the UI must not
 * pretend uploads work; "offline" means it is configured but not answering.
 */
export function useBackendStatus(): BackendStatus {
  const [status, setStatus] = useState<BackendStatus>(API_BASE ? "checking" : "not-configured");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    if (!API_BASE) return;
    let cancelled = false;
    let retry: ReturnType<typeof setTimeout> | undefined;
    void sharedHealthCheck().then((ok) => {
      if (cancelled) return;
      setStatus(ok ? "online" : "offline");
      // Keep trying quietly: the page reconnects on its own once the API answers.
      if (!ok) {
        retry = setTimeout(() => {
          resetBackendStatus();
          setAttempt((n) => n + 1);
        }, OFFLINE_RETRY_MS);
      }
    });
    return () => {
      cancelled = true;
      if (retry) clearTimeout(retry);
    };
  }, [attempt]);

  return status;
}

/**
 * True while the first health check has been running for more than
 * `afterMs` — i.e. the hosted API is most likely waking from sleep.
 */
export function useBackendWaking(afterMs = 2_500): boolean {
  const status = useBackendStatus();
  const [slow, setSlow] = useState(false);

  useEffect(() => {
    if (status !== "checking") return;
    const timer = setTimeout(() => setSlow(true), afterMs);
    return () => clearTimeout(timer);
  }, [status, afterMs]);

  return status === "checking" && slow;
}
