import { healthLabel } from "@/features/registry/scheduleModel";

const DOT: Record<string, string> = {
  healthy: "bg-[var(--status-success,#2e9e5b)]",
  warning: "bg-[var(--status-warning,#d99a00)]",
  failing: "bg-[var(--status-danger,#d13438)]",
  never_run: "bg-[var(--muted-foreground,#8a8a8a)]",
  disabled: "bg-[var(--muted-foreground,#8a8a8a)] opacity-50",
};

/** Colour dot plus the status word, so colour is never the only signal. */
export default function HealthBadge({ health }: { health: string }) {
  return (
    <span className="inline-flex items-center gap-2 whitespace-nowrap">
      <span
        aria-hidden="true"
        className={`inline-block h-2.5 w-2.5 rounded-full ${DOT[health] ?? DOT.never_run}`}
      />
      <span>{healthLabel(health)}</span>
    </span>
  );
}
