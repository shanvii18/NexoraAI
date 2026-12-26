import { Loader2 } from "lucide-react";
import { useBackendStatus, useBackendWaking } from "@/hooks/use-backend-status";
import { useShowingSavedCopy } from "@/lib/live-data";

/**
 * Tells the visitor why live data is not there yet instead of showing a
 * silent spinner: the free hosted API sleeps when idle and needs time to
 * start. Pages meanwhile show a saved copy of the catalogue (live-data.ts).
 */
export function WakeBanner() {
  const waking = useBackendWaking();
  const offline = useBackendStatus() === "offline";
  const savedCopy = useShowingSavedCopy();
  if (!waking && !(offline && savedCopy)) return null;

  return (
    <div
      role="status"
      className="fixed inset-x-0 top-0 z-50 flex items-center justify-center gap-2 border-b border-hairline bg-surface-raised/95 px-4 py-2 text-xs backdrop-blur"
    >
      <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" />
      {savedCopy
        ? "Showing saved data while the live server starts. It switches to live data by itself in a moment."
        : "Getting things ready… the first load can take up to a minute. Everything is fast after that."}
    </div>
  );
}
