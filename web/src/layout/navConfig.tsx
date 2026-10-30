import type { LucideIcon } from "lucide-react";
import {
  CalendarClock,
  FolderOpen,
  Layers,
  GitCompare,
  LayoutDashboard,
  Library,
  Link2,
  ListChecks,
  Network,
  Search,
  Settings,
  Shapes,
  Terminal,
} from "lucide-react";
import type { AppFeatures } from "@/hooks/useFeatures";

export type NavItem = {
  to: string;
  label: string;
  icon: LucideIcon;
  description?: string;
};

export type NavGroup = {
  id: string;
  label: string;
  items: NavItem[];
};

/** v3 IA (docs/plan/v3/22-ux-spec.md §2) */
export const NAV_GROUPS: NavGroup[] = [
  {
    id: "home",
    label: "Home",
    items: [{ to: "/", label: "Home", icon: LayoutDashboard }],
  },
  {
    id: "changes",
    label: "Changes",
    items: [{ to: "/changes", label: "Changes", icon: GitCompare }],
  },
  {
    id: "library",
    label: "Library",
    items: [{ to: "/vault", label: "Library", icon: FolderOpen }],
  },
  {
    id: "sources",
    label: "Sources",
    items: [
      { to: "/domains", label: "Domains", icon: Layers },
      { to: "/sources", label: "Sources", icon: Library },
    ],
  },
  {
    id: "activity",
    label: "Activity",
    items: [
      { to: "/jobs", label: "Activity", icon: ListChecks },
      { to: "/schedule", label: "Schedule", icon: CalendarClock },
    ],
  },
  {
    id: "explore",
    label: "Explore",
    items: [
      { to: "/links", label: "Links", icon: Link2 },
      { to: "/search", label: "Search", icon: Search },
      { to: "/graph", label: "Graph", icon: Network },
      { to: "/cypher", label: "Cypher", icon: Terminal, description: "Advanced — read-only console" },
      { to: "/ontology", label: "Ontology", icon: Shapes, description: "Advanced — schema & types" },
    ],
  },
  {
    id: "settings",
    label: "Settings",
    items: [{ to: "/settings", label: "Settings", icon: Settings }],
  },
];

export const ALL_NAV_ITEMS: NavItem[] = NAV_GROUPS.flatMap((g) => g.items);

const GRAPH_PATHS = new Set(["/graph", "/cypher", "/ontology"]);

export function navGroupsForFeatures(features: AppFeatures): NavGroup[] {
  return NAV_GROUPS.map((group) => {
    if (group.id !== "explore") return group;
    const items = group.items.filter((item) => {
      if (item.to === "/cypher" && !features.neo4j) return false;
      if (GRAPH_PATHS.has(item.to) && !features.graph) return false;
      return true;
    });
    return { ...group, items };
  }).filter((g) => g.items.length > 0);
}

export function navItemForPath(pathname: string): NavItem | undefined {
  const exact = ALL_NAV_ITEMS.find((n) => n.to === pathname);
  if (exact) return exact;
  return ALL_NAV_ITEMS.find((n) => n.to !== "/" && pathname.startsWith(n.to));
}
