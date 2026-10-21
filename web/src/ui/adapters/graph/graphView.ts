import type cytoscape from "cytoscape";
import type { StylesheetStyle } from "cytoscape";
import type { GraphLabelMode, GraphLayoutName } from "@/stores/graphViewStore";

export type GraphStyleSettings = {
  labelMode: GraphLabelMode;
  labelSize: number;
  edgeLabels: boolean;
};

export type ThemeTokens = {
  foreground: string;
  foregroundMuted: string;
  border: string;
  primary: string;
  surface: string;
};

export function resolveThemeTokens(root: HTMLElement = document.documentElement): ThemeTokens {
  const cs = getComputedStyle(root);
  return {
    foreground: cs.getPropertyValue("--foreground").trim() || "#1a1a1a",
    foregroundMuted: cs.getPropertyValue("--foreground-muted").trim() || "#666",
    border: cs.getPropertyValue("--border").trim() || "#ccc",
    primary: cs.getPropertyValue("--color-primary").trim() || "#0696d7",
    surface: cs.getPropertyValue("--surface-100").trim() || "#fff",
  };
}

export function layoutOptions(name: GraphLayoutName, spacing: number): Record<string, unknown> {
  const s = Math.max(0.5, Math.min(2, spacing));
  const base = {
    name,
    animate: true,
    randomize: false,
    nodeDimensionsIncludeLabels: true,
  };
  if (name === "fcose") {
    return {
      ...base,
      quality: "default",
      nodeRepulsion: 4500 * s * s,
      idealEdgeLength: 80 * s,
      nodeSeparation: 75 * s,
      nestingFactor: 0.1,
      gravity: 0.25,
      tile: true,
      tilingPaddingVertical: 20 * s,
      tilingPaddingHorizontal: 20 * s,
    };
  }
  if (name === "cose") {
    return {
      ...base,
      spacingFactor: s,
      avoidOverlap: true,
      nodeRepulsion: 8000 * s,
      idealEdgeLength: 100 * s,
    };
  }
  return {
    ...base,
    spacingFactor: s,
    avoidOverlap: true,
  };
}

/** Exponential wheel zoom: one notch ≈ ×1.25 at speed 1 */
export function wheelZoomFactor(deltaY: number, speed: number): number {
  const clampedSpeed = Math.max(0.25, Math.min(3, speed));
  const exponent = (-deltaY / 100) * clampedSpeed * 0.35;
  const factor = Math.exp(exponent);
  return Math.max(0.5, Math.min(2, factor));
}

const LABEL_HIDDEN = "label-hidden";
const LABEL_VISIBLE = "label-visible";

export function buildStylesheet(theme: ThemeTokens, settings: GraphStyleSettings): StylesheetStyle[] {
  const { labelSize, edgeLabels } = settings;
  const chip = theme.surface;

  return [
    {
      selector: "node",
      style: {
        label: "data(label)",
        "font-size": `${labelSize}px`,
        "text-wrap": "ellipsis",
        "text-max-width": "120px",
        color: theme.foreground,
        "text-valign": "bottom",
        "text-halign": "center",
        "text-margin-y": 6,
        "text-background-color": chip,
        "text-background-opacity": 0.92,
        "text-background-padding": "2px",
        "text-background-shape": "roundrectangle",
        "min-zoomed-font-size": settings.labelMode === "auto" ? 9 : 0,
        width: "data(size)",
        height: "data(size)",
        "background-color": "data(color)",
      },
    },
    {
      selector: `.${LABEL_HIDDEN}`,
      style: {
        label: "",
        "text-opacity": 0,
      },
    },
    {
      selector: `.${LABEL_VISIBLE}`,
      style: {
        "text-opacity": 1,
      },
    },
    {
      selector: ".group-node",
      style: {
        shape: "round-rectangle",
        "background-opacity": 0.12,
        "border-width": 1,
        "border-color": theme.border,
        padding: 16,
        "text-valign": "top",
        "text-halign": "center",
        "text-margin-y": -8,
        "font-weight": "bold",
        "font-size": `${labelSize + 1}px`,
        "text-background-opacity": 0,
      },
    },
    {
      selector: "edge",
      style: {
        width: 1,
        "line-color": theme.border,
        "curve-style": "bezier",
        opacity: 0.55,
        label: edgeLabels ? "data(label)" : "",
        "font-size": Math.max(8, labelSize - 2),
        color: theme.foregroundMuted,
        "text-rotation": "autorotate",
        "text-margin-y": -8,
      },
    },
    {
      selector: "edge:selected",
      style: { opacity: 1, width: 1.5 },
    },
    {
      selector: "node:selected",
      style: { "border-width": 2, "border-color": theme.primary },
    },
  ] as StylesheetStyle[];
}

export function applyLabelModeClasses(
  cy: cytoscape.Core,
  mode: GraphLabelMode,
  selectedId: string | null | undefined,
  hoveredId: string | null,
): void {
  cy.batch(() => {
    cy.nodes(".entity-node").removeClass(`${LABEL_HIDDEN} ${LABEL_VISIBLE}`);
    if (mode === "always") {
      cy.nodes(".entity-node").addClass(LABEL_VISIBLE);
      return;
    }
    if (mode === "auto") {
      return;
    }
    const show = new Set<string>();
    if (selectedId) {
      show.add(selectedId);
      cy.getElementById(selectedId).neighborhood("node").forEach((n) => {
        if (!n.id().startsWith("group:")) show.add(n.id());
      });
    }
    if (hoveredId && !hoveredId.startsWith("group:")) show.add(hoveredId);
    cy.nodes(".entity-node").forEach((n) => {
      if (show.has(n.id())) n.addClass(LABEL_VISIBLE);
      else n.addClass(LABEL_HIDDEN);
    });
  });
}
