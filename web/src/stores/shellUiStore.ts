import { STORAGE_KEYS } from "@/brand";
import { create } from "zustand";
import { persist } from "zustand/middleware";

type VaultLayoutState = {
  explorerSize: number;
  inspectorSize: number;
  explorerOpen: boolean;
  inspectorOpen: boolean;
};

export type VaultEditorMode = "preview" | "edit" | "split";

type ShellUiState = {
  collapsedGroups: string[];
  toggleGroup: (id: string) => void;
  contextPanelOpen: boolean;
  setContextPanelOpen: (open: boolean) => void;
  contextPanelWidth: number;
  setContextPanelWidth: (px: number) => void;
  sidebarCollapsed: boolean;
  setSidebarCollapsed: (collapsed: boolean) => void;
  toggleSidebar: () => void;
  vaultLayout: VaultLayoutState;
  setVaultLayout: (patch: Partial<VaultLayoutState>) => void;
  toggleVaultExplorer: () => void;
  toggleVaultInspector: () => void;
  vaultEditorMode: VaultEditorMode;
  setVaultEditorMode: (mode: VaultEditorMode) => void;
  diagnosticsOpen: boolean;
  setDiagnosticsOpen: (open: boolean) => void;
  toggleDiagnostics: () => void;
  diagnosticsHeight: number;
  setDiagnosticsHeight: (px: number) => void;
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
      collapsedGroups: [],
      toggleGroup: (id) => {
        const cur = get().collapsedGroups;
        set({ collapsedGroups: cur.includes(id) ? cur.filter((g) => g !== id) : [...cur, id] });
      },
      contextPanelOpen: true,
      setContextPanelOpen: (open) => set({ contextPanelOpen: open }),
      contextPanelWidth: 280,
      setContextPanelWidth: (px) => set({ contextPanelWidth: Math.max(200, Math.min(480, px)) }),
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
      vaultEditorMode: "preview",
      setVaultEditorMode: (mode) => set({ vaultEditorMode: mode }),
      diagnosticsOpen: false,
      setDiagnosticsOpen: (open) => set({ diagnosticsOpen: open }),
      toggleDiagnostics: () => set({ diagnosticsOpen: !get().diagnosticsOpen }),
      diagnosticsHeight: 200,
      setDiagnosticsHeight: (px) =>
        set({ diagnosticsHeight: Math.max(120, Math.min(Math.round(window.innerHeight * 0.45), px)) }),
    }),
    { name: STORAGE_KEYS.shellUi.key },
  ),
);
