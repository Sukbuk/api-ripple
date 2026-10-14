import type { LucideIcon } from "lucide-react";
import {
  CalendarClock,
  FolderOpen,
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

/** v2 IA (docs/plan/v2/12-ui-ux-spec.md §2) */
export const NAV_GROUPS: NavGroup[] = [
  {
    id: "home",
    label: "Home",
    items: [{ to: "/", label: "Overview", icon: LayoutDashboard }],
  },
  {
    id: "vault",
    label: "Vault",
    items: [{ to: "/vault", label: "Files", icon: FolderOpen }],
  },
  {
    id: "changes",
    label: "Changes",
    items: [{ to: "/changes", label: "Timeline", icon: GitCompare }],
  },
  {
    id: "sync",
    label: "Sync",
    items: [
      { to: "/sources", label: "Sources", icon: Library },
      { to: "/schedule", label: "Schedule", icon: CalendarClock },
      { to: "/jobs", label: "Activity", icon: ListChecks },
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
