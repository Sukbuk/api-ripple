import type { LucideIcon } from "lucide-react";
import {
  CalendarClock,
  FolderOpen,
  GitCompare,
  LayoutDashboard,
  Library,
  ListChecks,
  Network,
  Search,
  Settings,
  Shapes,
  Terminal,
} from "lucide-react";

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

export function navItemForPath(pathname: string): NavItem | undefined {
  const exact = ALL_NAV_ITEMS.find((n) => n.to === pathname);
  if (exact) return exact;
  return ALL_NAV_ITEMS.find((n) => n.to !== "/" && pathname.startsWith(n.to));
}
