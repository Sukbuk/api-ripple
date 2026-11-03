import type { LucideIcon } from "lucide-react";
import {
  Layers,
  LayoutDashboard,
  Library,
  Link2,
  Settings,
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
  /** Set false to keep the group label static; otherwise it folds and state is remembered. */
  collapsible?: boolean;
};

/** v6 IA (docs/plan/v6/50-second-opinion.md §3) — five primary destinations, six items max. */
export const NAV_GROUPS: NavGroup[] = [
  {
    id: "today",
    label: "Today",
    collapsible: false,
    items: [{ to: "/", label: "Today", icon: LayoutDashboard }],
  },
  {
    id: "library",
    label: "Library",
    collapsible: false,
    items: [{ to: "/library", label: "Library", icon: Library }],
  },
  {
    id: "sources",
    label: "Sources",
    collapsible: false,
    items: [{ to: "/sources", label: "Sources", icon: Layers }],
  },
  {
    id: "explore",
    label: "Explore",
    collapsible: false,
    items: [{ to: "/explore/links", label: "Explore", icon: Link2 }],
  },
  {
    id: "settings",
    label: "Settings",
    collapsible: false,
    items: [{ to: "/settings", label: "Settings", icon: Settings }],
  },
];

export const ALL_NAV_ITEMS: NavItem[] = NAV_GROUPS.flatMap((g) => g.items);

export function navGroupsForFeatures(features: AppFeatures): NavGroup[] {
  void features;
  return NAV_GROUPS;
}

export function navItemForPath(pathname: string): NavItem | undefined {
  if (pathname.startsWith("/d/") || pathname.startsWith("/domains")) {
    return ALL_NAV_ITEMS.find((n) => n.to === "/sources");
  }
  if (pathname.startsWith("/library") || pathname.startsWith("/vault") || pathname.startsWith("/postman")) {
    return ALL_NAV_ITEMS.find((n) => n.to === "/library");
  }
  if (pathname.startsWith("/explore")) {
    return ALL_NAV_ITEMS.find((n) => n.to === "/explore/links");
  }
  if (pathname.startsWith("/runs") || pathname.startsWith("/jobs") || pathname.startsWith("/schedule")) {
    return ALL_NAV_ITEMS.find((n) => n.to === "/sources");
  }
  const exact = ALL_NAV_ITEMS.find((n) => n.to === pathname);
  if (exact) return exact;
  return ALL_NAV_ITEMS.find((n) => n.to !== "/" && pathname.startsWith(n.to));
}
