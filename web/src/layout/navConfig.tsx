import type { LucideIcon } from "lucide-react";
import {
  CalendarClock,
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

export const NAV_GROUPS: NavGroup[] = [
  {
    id: "monitor",
    label: "Monitor",
    items: [
      { to: "/", label: "Overview", icon: LayoutDashboard },
      { to: "/changes", label: "Changes", icon: GitCompare },
      { to: "/jobs", label: "Jobs", icon: ListChecks },
    ],
  },
  {
    id: "explore",
    label: "Explore",
    items: [
      { to: "/graph", label: "Graph", icon: Network },
      { to: "/search", label: "Search", icon: Search },
      { to: "/cypher", label: "Cypher", icon: Terminal, description: "Advanced — read-only console" },
      { to: "/ontology", label: "Ontology", icon: Shapes, description: "Advanced — schema & types" },
    ],
  },
  {
    id: "configure",
    label: "Configure",
    items: [
      { to: "/sources", label: "Sources", icon: Library },
      { to: "/schedule", label: "Schedule", icon: CalendarClock },
      { to: "/settings", label: "Settings", icon: Settings },
    ],
  },
];

export const ALL_NAV_ITEMS: NavItem[] = NAV_GROUPS.flatMap((g) => g.items);

export function navItemForPath(pathname: string): NavItem | undefined {
  const exact = ALL_NAV_ITEMS.find((n) => n.to === pathname);
  if (exact) return exact;
  return ALL_NAV_ITEMS.find((n) => n.to !== "/" && pathname.startsWith(n.to));
}
