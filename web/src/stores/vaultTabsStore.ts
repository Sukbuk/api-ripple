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
  closeTab: (id: string) => void;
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
        const next = get().tabs.filter((t) => t.id !== id);
        const active =
          get().activeTabId === id ? (next.at(-1)?.id ?? null) : get().activeTabId;
        set({ tabs: next, activeTabId: active });
      },
      setActive: (id) => set({ activeTabId: id }),
      markDirty: (id, dirty) =>
        set({
          tabs: get().tabs.map((t) => (t.id === id ? { ...t, dirty } : t)),
        }),
    }),
    { name: "tas-vault-tabs-v1" },
  ),
);
