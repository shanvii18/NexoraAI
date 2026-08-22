import { cn } from "@/lib/utils";

export function NexoraMark({ className }: { className?: string }) {
  return (
    <svg viewBox="0 0 32 32" className={cn("h-7 w-7", className)} aria-hidden="true">
      <defs>
        <linearGradient id="nx-mark" x1="0" y1="0" x2="1" y2="1">
          <stop offset="0%" stopColor="var(--primary)" />
          <stop offset="55%" stopColor="var(--violet)" />
          <stop offset="100%" stopColor="var(--cyan)" />
        </linearGradient>
      </defs>
      <path
        d="M6 25V7l20 18V7"
        fill="none"
        stroke="url(#nx-mark)"
        strokeWidth="2.6"
        strokeLinecap="square"
        strokeLinejoin="miter"
      />
      <circle cx="26" cy="7" r="2.6" fill="url(#nx-mark)" />
    </svg>
  );
}

export function NexoraLogo({
  collapsed = false,
  className,
}: {
  collapsed?: boolean;
  className?: string;
}) {
  return (
    <div className={cn("flex items-center gap-2.5", className)}>
      <span className="grid h-9 w-9 place-items-center rounded-lg border border-hairline bg-surface-raised">
        <NexoraMark className="h-[18px] w-[18px]" />
      </span>
      {!collapsed && (
        <span className="leading-none">
          <span className="block font-display text-[15px] font-bold tracking-[0.24em] text-foreground">
            NEXORA
          </span>
          <span className="mt-1 block font-mono text-[9px] tracking-[0.18em] text-muted-foreground">
            PRODUCT INTELLIGENCE
          </span>
        </span>
      )}
    </div>
  );
}
