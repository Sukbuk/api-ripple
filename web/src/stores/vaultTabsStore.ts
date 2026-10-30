import { STORAGE_KEYS } from "@/brand";
import { create } from "zustand";
import { persist } from "zustand/middleware";

export type VaultTab = {
  id: string;
  path: string;
  title: string;
  dirty?: boolean;
};

type VaultTabsState = {
  tabs: VaultTab[];
  activeTabId: string | null;
  openTab: (tab: VaultTab) => void;
  closeTab: (id: string) => string | null;
  setActive: (id: string) => void;
  markDirty: (id: string, dirty: boolean) => void;
};

export const useVaultTabsStore = create<VaultTabsState>()(
  persist(
    (set, get) => ({
      tabs: [],
      activeTabId: null,
      openTab: (tab) => {
        const existing = get().tabs.find((t) => t.id === tab.id);
        if (existing) {
          set({ activeTabId: tab.id });
          return;
        }
        set({ tabs: [...get().tabs, tab], activeTabId: tab.id });
      },
      closeTab: (id) => {
        const tabs = get().tabs;
        const next = tabs.filter((t) => t.id !== id);
        const wasActive = get().activeTabId === id;
        const nextActiveId = wasActive ? (next.at(-1)?.id ?? null) : get().activeTabId;
        set({ tabs: next, activeTabId: nextActiveId });
        if (!wasActive) return null;
        return next.find((t) => t.id === nextActiveId)?.path ?? null;
      },
      setActive: (id) => set({ activeTabId: id }),
      markDirty: (id, dirty) =>
        set({
          tabs: get().tabs.map((t) => (t.id === id ? { ...t, dirty } : t)),
        }),
    }),
    { name: STORAGE_KEYS.vaultTabs.key },
  ),
);
