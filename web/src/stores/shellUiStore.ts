import { create } from "zustand";
import { persist } from "zustand/middleware";

type VaultLayoutState = {
  explorerSize: number;
  inspectorSize: number;
  explorerOpen: boolean;
  inspectorOpen: boolean;
};

type ShellUiState = {
  sidebarCollapsed: boolean;
  setSidebarCollapsed: (collapsed: boolean) => void;
  toggleSidebar: () => void;
  vaultLayout: VaultLayoutState;
  setVaultLayout: (patch: Partial<VaultLayoutState>) => void;
  toggleVaultExplorer: () => void;
  toggleVaultInspector: () => void;
};

const defaultVaultLayout: VaultLayoutState = {
  explorerSize: 22,
  inspectorSize: 24,
  explorerOpen: true,
  inspectorOpen: true,
};

export const useShellUiStore = create<ShellUiState>()(
  persist(
    (set, get) => ({
      sidebarCollapsed: false,
      setSidebarCollapsed: (collapsed) => set({ sidebarCollapsed: collapsed }),
      toggleSidebar: () => set({ sidebarCollapsed: !get().sidebarCollapsed }),
      vaultLayout: defaultVaultLayout,
      setVaultLayout: (patch) =>
        set({ vaultLayout: { ...get().vaultLayout, ...patch } }),
      toggleVaultExplorer: () =>
        set({
          vaultLayout: {
            ...get().vaultLayout,
            explorerOpen: !get().vaultLayout.explorerOpen,
          },
        }),
      toggleVaultInspector: () =>
        set({
          vaultLayout: {
            ...get().vaultLayout,
            inspectorOpen: !get().vaultLayout.inspectorOpen,
          },
        }),
    }),
    { name: "tas-shell-ui-v2" },
  ),
);
