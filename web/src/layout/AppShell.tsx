import {
  Box,
  Button,
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  NotificationToaster,
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarHeader,
  SidebarNavItem,
  Stack,
  StatusBar,
  StatusBarItem,
  TopNav,
  Typography,
} from "@adsk/weave-shadcn";
import { useCallback, useEffect, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import { useJobEventsConnected } from "@/jobs/useActiveJob";
import { useJobAction } from "@/jobs/useJobAction";
import SkipLink from "@/components/SkipLink";
import ThemeMenu from "@/theme/ThemeMenu";

const NAV = [
  { to: "/", label: "Overview" },
  { to: "/graph", label: "Graph" },
  { to: "/cypher", label: "Cypher" },
  { to: "/ontology", label: "Ontology" },
  { to: "/changes", label: "Changes" },
  { to: "/jobs", label: "Jobs" },
  { to: "/schedule", label: "Schedule" },
  { to: "/sources", label: "Sources" },
  { to: "/settings", label: "Settings" },
];

export default function AppShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const [cmdOpen, setCmdOpen] = useState(false);
  const [health, setHealth] = useState<Record<string, unknown> | null>(null);
  const sseConnected = useJobEventsConnected();
  const syncJob = useJobAction("sync");
  const graphJob = useJobAction("graph_rebuild");
  const neoJob = useJobAction("neo4j_sync");

  const refreshHealth = useCallback(() => {
    api<Record<string, unknown>>("/api/system/health").then(setHealth).catch(() => setHealth(null));
  }, []);

  useEffect(() => {
    refreshHealth();
    const t = setInterval(refreshHealth, 15000);
    return () => clearInterval(t);
  }, [refreshHealth]);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "k") {
        e.preventDefault();
        setCmdOpen(true);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const neo = health?.neo4j as { ok?: boolean } | undefined;
  const sched = health?.scheduler as { next_run?: string; enabled?: boolean } | undefined;
  const active = health?.active_job as { kind?: string; status?: string } | null | undefined;

  const runSync = () => void syncJob.start();
  const runGraph = () => void graphJob.start();
  const runNeo = () => void neoJob.start();

  return (
    <>
      <SkipLink />
      <NotificationToaster />
      <Box className="flex h-full min-h-screen flex-col">
        <TopNav productName="tas-sync" />
        <Box className="flex min-h-0 flex-1">
          <Sidebar
            className="shrink-0"
            activeItemId={location.pathname}
            onItemSelect={(id: string) => navigate(id)}
          >
            <SidebarHeader>
              <Typography variant="label">Navigation</Typography>
            </SidebarHeader>
            <SidebarContent>
              {NAV.map((item) => (
                <SidebarNavItem key={item.to} id={item.to} as={Link} to={item.to}>
                  {item.label}
                </SidebarNavItem>
              ))}
            </SidebarContent>
            <SidebarFooter>
              <Stack gap="sm">
                <Button
                  variant="solid"
                  size="sm"
                  onClick={runSync}
                  disabled={syncJob.isStarting}
                  aria-busy={syncJob.isStarting}
                >
                  Run sync
                </Button>
                <Button
                  variant="outline"
                  size="sm"
                  onClick={runGraph}
                  disabled={graphJob.isStarting}
                >
                  Rebuild graph
                </Button>
                <ThemeMenu />
              </Stack>
            </SidebarFooter>
          </Sidebar>
          <Box id="main" className="min-w-0 flex-1 overflow-auto p-4" role="main">
            <Outlet />
          </Box>
        </Box>
        <StatusBar>
          <StatusBarItem>
            Job: {active ? `${active.kind} (${active.status})` : "idle"}
          </StatusBarItem>
          <StatusBarItem>API events: {sseConnected ? "live" : "reconnecting"}</StatusBarItem>
          <StatusBarItem>Neo4j: {neo?.ok ? "connected" : "offline"}</StatusBarItem>
          <StatusBarItem>
            Schedule: {sched?.enabled ? sched.next_run ?? "enabled" : "off"}
          </StatusBarItem>
        </StatusBar>
      </Box>
      <CommandDialog open={cmdOpen} onOpenChange={setCmdOpen}>
        <CommandInput placeholder="Search or run action… (Ctrl+K)" />
        <CommandList>
          <CommandEmpty>No results.</CommandEmpty>
          <CommandGroup heading="Navigate">
            {NAV.map((n) => (
              <CommandItem key={n.to} onSelect={() => { navigate(n.to); setCmdOpen(false); }}>
                {n.label}
              </CommandItem>
            ))}
          </CommandGroup>
          <CommandGroup heading="Actions">
            <CommandItem onSelect={() => { runSync(); setCmdOpen(false); }}>Run sync</CommandItem>
            <CommandItem onSelect={() => { runGraph(); setCmdOpen(false); }}>Rebuild graph</CommandItem>
            <CommandItem onSelect={() => { runNeo(); setCmdOpen(false); }}>Push to Neo4j</CommandItem>
          </CommandGroup>
        </CommandList>
      </CommandDialog>
    </>
  );
}
