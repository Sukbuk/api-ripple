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
  ThemeProvider,
  TopNav,
  Typography,
  notify,
} from "@adsk/weave-shadcn";
import { useCallback, useEffect, useState } from "react";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { api, postJson } from "@/api/client";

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

  useEffect(() => {
    const es = new EventSource("/api/events");
    es.onmessage = (ev) => {
      try {
        const data = JSON.parse(ev.data) as { type?: string; kind?: string };
        if (data.type?.startsWith("job_")) {
          notify({ title: data.type, description: data.kind ?? "" });
          refreshHealth();
        }
      } catch {
        /* ignore */
      }
    };
    return () => es.close();
  }, [refreshHealth]);

  const runJob = async (kind: string) => {
    await postJson("/api/jobs", { kind, params: {} });
    notify({ title: "Job queued", description: kind });
    refreshHealth();
  };

  const neo = health?.neo4j as { ok?: boolean } | undefined;
  const sched = health?.scheduler as { next_run?: string; enabled?: boolean } | undefined;
  const active = health?.active_job as { kind?: string; status?: string } | null | undefined;

  return (
    <ThemeProvider defaultTheme="light-gray-medium">
      <NotificationToaster />
      <Box className="flex h-full min-h-screen flex-col">
        <TopNav productName="tas-sync" />
        <Box className="flex min-h-0 flex-1">
          <Sidebar
            className="shrink-0"
            activeItemId={location.pathname}
            onItemSelect={(id) => navigate(id)}
          >
            <SidebarHeader>
              <Typography variant="label">Control plane</Typography>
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
                <Button variant="solid" size="sm" onClick={() => runJob("sync")}>Run sync</Button>
                <Button variant="outline" size="sm" onClick={() => runJob("graph_rebuild")}>
                  Rebuild graph
                </Button>
              </Stack>
            </SidebarFooter>
          </Sidebar>
          <Box className="min-w-0 flex-1 overflow-auto p-4">
            <Outlet />
          </Box>
        </Box>
        <StatusBar>
          <StatusBarItem>
            Job: {active ? `${active.kind} (${active.status})` : "idle"}
          </StatusBarItem>
          <StatusBarItem>Neo4j: {neo?.ok ? "connected" : "offline"}</StatusBarItem>
          <StatusBarItem>
            Schedule: {sched?.enabled ? sched.next_run ?? "enabled" : "off"}
          </StatusBarItem>
        </StatusBar>
      </Box>
      <CommandDialog open={cmdOpen} onOpenChange={setCmdOpen}>
        <CommandInput placeholder="Search or run action…" />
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
            <CommandItem onSelect={() => { runJob("sync"); setCmdOpen(false); }}>Run sync</CommandItem>
            <CommandItem onSelect={() => { runJob("graph_rebuild"); setCmdOpen(false); }}>
              Rebuild graph
            </CommandItem>
            <CommandItem onSelect={() => { runJob("neo4j_sync"); setCmdOpen(false); }}>
              Push to Neo4j
            </CommandItem>
          </CommandGroup>
        </CommandList>
      </CommandDialog>
    </ThemeProvider>
  );
}
