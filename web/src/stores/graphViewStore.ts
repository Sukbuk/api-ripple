import { STORAGE_KEYS } from "@/brand";
import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { GraphGroupBy } from "@/ui/adapters/graph/graphGrouping";

export type GraphLayoutName = "fcose" | "cose" | "concentric" | "breadthfirst" | "grid";
export type GraphLabelMode = "auto" | "always" | "selected";

export type GraphPanelSizes = {
  filters: number;
  canvas: number;
  inspector: number;
};

type GraphViewState = {
  filtersOpen: boolean;
  inspectorOpen: boolean;
  focusMode: boolean;
  panelSizes: GraphPanelSizes;
  groupBy: GraphGroupBy;
  showLegend: boolean;
  layout: GraphLayoutName;
  spacing: number;
  labelMode: GraphLabelMode;
  labelSize: number;
  edgeLabels: boolean;
  zoomSpeed: number;
  setGraphView: (patch: Partial<Omit<GraphViewState, "setGraphView" | "toggleFilters" | "toggleInspector" | "toggleFocusMode" | "reset">>) => void;
  toggleFilters: () => void;
  toggleInspector: () => void;
  toggleFocusMode: () => void;
  reset: () => void;
};

export const defaultGraphPanelSizes: GraphPanelSizes = {
  filters: 22,
  canvas: 56,
  inspector: 22,
};

export const defaultGraphViewState = {
  filtersOpen: true,
  inspectorOpen: true,
  focusMode: false,
  panelSizes: defaultGraphPanelSizes,
  groupBy: "api" as GraphGroupBy,
  showLegend: true,
  layout: "fcose" as GraphLayoutName,
  spacing: 1,
  labelMode: "auto" as GraphLabelMode,
  labelSize: 11,
  edgeLabels: false,
  zoomSpeed: 1,
};

export const useGraphViewStore = create<GraphViewState>()(
  persist(
    (set, get) => ({
      ...defaultGraphViewState,
      setGraphView: (patch) => set(patch),
      toggleFilters: () => set({ filtersOpen: !get().filtersOpen }),
      toggleInspector: () => set({ inspectorOpen: !get().inspectorOpen }),
      toggleFocusMode: () => set({ focusMode: !get().focusMode }),
      reset: () =>
        set({
          ...defaultGraphViewState,
          panelSizes: { ...defaultGraphPanelSizes },
        }),
    }),
    { name: STORAGE_KEYS.graphView.key },
  ),
);
