import type { LucideIcon } from "lucide-react";
import {
  FileCode2,
  Presentation,
  Layers,
  LayoutDashboard,
  Library,
  Link2,
  Network,
  Search,
  Settings,
  Shapes,
  Terminal,
  UploadCloud,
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
  /** Set false to keep the group label static; collapsible by default. */
  collapsible?: boolean;
};

/** v6 top-level groups with Library and Explore sub-routes (docs/plan/v6/50-second-opinion.md §Explore). */
export const NAV_GROUPS: NavGroup[] = [
  {
    id: "today",
    label: "Today",
    items: [{ to: "/", label: "Today", icon: LayoutDashboard }],
  },
  {
    id: "library",
    label: "Library",
    items: [
      { to: "/library", label: "Notes", icon: Library },
      { to: "/postman", label: "Postman", icon: FileCode2 },
      {
        to: "/coaching",
        label: "Coaching decks",
        icon: Presentation,
        description: "PowerPoint decks from synced API docs",
      },
    ],
  },
  {
    id: "sources",
    label: "Sources",
    items: [{ to: "/sources", label: "Sources", icon: Layers }],
  },
  {
    id: "explore",
    label: "Explore",
    items: [
      { to: "/explore/links", label: "Links", icon: Link2 },
      { to: "/explore/search", label: "Search", icon: Search },
      { to: "/explore/graph", label: "Graph", icon: Network },
      {
        to: "/explore/cypher",
        label: "Cypher",
        icon: Terminal,
        description: "Advanced — read-only console",
      },
      {
        to: "/explore/ontology",
        label: "Ontology",
        icon: Shapes,
        description: "Advanced — schema & types",
      },
    ],
  },
  {
    id: "pipeline",
    label: "Pipeline",
    items: [
      {
        to: "/pipeline",
        label: "Pipeline",
        icon: UploadCloud,
        description: "Preview and push data to the CMS",
      },
    ],
  },
  {
    id: "settings",
    label: "Settings",
    items: [{ to: "/settings", label: "Settings", icon: Settings }],
  },
];

export const ALL_NAV_ITEMS: NavItem[] = NAV_GROUPS.flatMap((g) => g.items);

const EXPLORE_GRAPH_PATHS = new Set(["/explore/graph", "/explore/cypher", "/explore/ontology"]);

export function navGroupsForFeatures(features: AppFeatures): NavGroup[] {
  return NAV_GROUPS.map((group) => {
    if (group.id === "pipeline") {
      return { ...group, items: features.cms_push ? group.items : [] };
    }
    if (group.id === "library") {
      const items = group.items.filter((item) => {
        if (item.to === "/coaching" && !features.coaching_decks) return false;
        return true;
      });
      return { ...group, items };
    }
    if (group.id !== "explore") return group;
    const items = group.items.filter((item) => {
      if (item.to === "/explore/cypher" && !features.neo4j) return false;
      if (EXPLORE_GRAPH_PATHS.has(item.to) && !features.graph) return false;
      return true;
    });
    return { ...group, items };
  }).filter((g) => g.items.length > 0);
}

export function navItemForPath(pathname: string): NavItem | undefined {
  if (pathname.startsWith("/d/") || pathname.startsWith("/domains")) {
    return ALL_NAV_ITEMS.find((n) => n.to === "/sources");
  }
  if (pathname.startsWith("/postman")) {
    return ALL_NAV_ITEMS.find((n) => n.to === "/postman");
  }
  if (pathname.startsWith("/coaching")) {
    return ALL_NAV_ITEMS.find((n) => n.to === "/coaching");
  }
  if (pathname.startsWith("/library") || pathname.startsWith("/vault")) {
    return ALL_NAV_ITEMS.find((n) => n.to === "/library");
  }
  if (pathname.startsWith("/explore")) {
    const exploreItems = ALL_NAV_ITEMS.filter((n) => n.to.startsWith("/explore/"));
    const match = exploreItems.find(
      (n) => pathname === n.to || pathname.startsWith(`${n.to}/`),
    );
    if (match) return match;
  }
  if (pathname.startsWith("/runs") || pathname.startsWith("/jobs") || pathname.startsWith("/schedule")) {
    return ALL_NAV_ITEMS.find((n) => n.to === "/sources");
  }
  if (pathname.startsWith("/pipeline")) {
    return ALL_NAV_ITEMS.find((n) => n.to === "/pipeline");
  }
  const exact = ALL_NAV_ITEMS.find((n) => n.to === pathname);
  if (exact) return exact;
  return ALL_NAV_ITEMS.find((n) => n.to !== "/" && pathname.startsWith(n.to));
}
