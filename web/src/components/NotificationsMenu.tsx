import { NotificationFlyout, type Notification } from "@adsk/weave-shadcn";
import { useMemo } from "react";
import { useNotificationsStore } from "@/stores/notificationsStore";

export default function NotificationsMenu() {
  const items = useNotificationsStore((s) => s.items);
  const markRead = useNotificationsStore((s) => s.markRead);
  const markAllRead = useNotificationsStore((s) => s.markAllRead);
  const dismiss = useNotificationsStore((s) => s.dismiss);
  const clearAll = useNotificationsStore((s) => s.clearAll);

  const notifications = useMemo<Notification[]>(
    () =>
      items.map((n) => ({
        id: n.id,
        title: n.title,
        description: n.description,
        timestamp: n.timestamp,
        read: n.read,
        severity: n.severity,
        onClick: () => {
          markRead(n.id);
          n.onClick?.();
        },
      })),
    [items, markRead],
  );

  return (
    <NotificationFlyout
      notifications={notifications}
      onMarkRead={markRead}
      onMarkAllRead={markAllRead}
      onDismiss={dismiss}
      onClearAll={clearAll}
      maxHeight="420px"
      className="min-w-0"
    />
  );
}
