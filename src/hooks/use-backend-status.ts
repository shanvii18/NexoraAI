import { useEffect, useState } from "react";
import { API_BASE, checkBackendHealth } from "@/lib/api";

export type BackendStatus = "checking" | "online" | "offline" | "not-configured";

// One health check per page load, shared by every component that asks.
let pending: Promise<boolean> | null = null;

function sharedHealthCheck(): Promise<boolean> {
  pending ??= checkBackendHealth();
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

  useEffect(() => {
    if (!API_BASE) return;
    let cancelled = false;
    void sharedHealthCheck().then((ok) => {
      if (!cancelled) setStatus(ok ? "online" : "offline");
    });
    return () => {
      cancelled = true;
    };
  }, []);

  return status;
}
