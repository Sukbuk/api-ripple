import { create } from "zustand";

export type AppNotificationSeverity = "info" | "success" | "warning" | "error";

export type AppNotification = {
  id: string;
  title: string;
  description?: string;
  severity: AppNotificationSeverity;
  timestamp: string;
  read: boolean;
  onClick?: () => void;
};

const MAX_NOTIFICATIONS = 50;

type NotificationsState = {
  items: AppNotification[];
  /** Adds a notification, or replaces the existing one with the same id. */
  push: (item: Omit<AppNotification, "timestamp" | "read">) => void;
  markRead: (id: string) => void;
  markAllRead: () => void;
  dismiss: (id: string) => void;
  clearAll: () => void;
};

export const useNotificationsStore = create<NotificationsState>()((set) => ({
  items: [],
  push: (item) =>
    set((s) => {
      const entry: AppNotification = { ...item, timestamp: new Date().toISOString(), read: false };
      const rest = s.items.filter((n) => n.id !== item.id);
      return { items: [entry, ...rest].slice(0, MAX_NOTIFICATIONS) };
    }),
  markRead: (id) =>
    set((s) => ({ items: s.items.map((n) => (n.id === id ? { ...n, read: true } : n)) })),
  markAllRead: () => set((s) => ({ items: s.items.map((n) => ({ ...n, read: true })) })),
  dismiss: (id) => set((s) => ({ items: s.items.filter((n) => n.id !== id) })),
  clearAll: () => set({ items: [] }),
}));
