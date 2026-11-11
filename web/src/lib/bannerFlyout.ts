import type { AppNotificationSeverity } from "@/stores/notificationsStore";
import { useNotificationsStore } from "@/stores/notificationsStore";

/** Save a dismissed banner in the notification flyout (no toast). */
export function recordBannerInFlyout(opts: {
  id: string;
  title: string;
  description?: string;
  severity?: AppNotificationSeverity;
}): void {
  useNotificationsStore.getState().push({
    id: opts.id,
    title: opts.title,
    description: opts.description,
    severity: opts.severity ?? "info",
  });
}
