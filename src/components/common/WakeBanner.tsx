import { Loader2 } from "lucide-react";
import { useBackendWaking } from "@/hooks/use-backend-status";

/**
 * Tells the visitor why the first load is slow instead of showing a silent
 * spinner: the free hosted API sleeps when idle and needs time to start.
 */
export function WakeBanner() {
  const waking = useBackendWaking();
  if (!waking) return null;

  return (
    <div
      role="status"
      className="fixed inset-x-0 top-0 z-50 flex items-center justify-center gap-2 border-b border-hairline bg-surface-raised/95 px-4 py-2 text-xs backdrop-blur"
    >
      <Loader2 className="h-3.5 w-3.5 animate-spin text-primary" />
      Waking up the free API server — the first load after a quiet period can take up to a minute.
      Everything is fast after that.
    </div>
  );
}
