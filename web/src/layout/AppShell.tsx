import { APP_NAME } from "@/brand";
import {
  Box,
  Breadcrumb,
  BreadcrumbItem,
  BreadcrumbLink,
  BreadcrumbList,
  BreadcrumbPage,
  Button,
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
  IconButton,
  NotificationToaster,
  Sheet,
  SheetContent,
  Sidebar,
  SidebarContent,
  SidebarFooter,
  SidebarGroup,
  SidebarHeader,
  SidebarNavItem,
  Stack,
  Status,
  StatusBar,
  StatusBarItem,
  TopNav,
  Typography,
} from "@adsk/weave-shadcn";
import { ChevronRight, HelpCircle, Menu, Search } from "lucide-react";
import type { ReactNode } from "react";
import { Suspense, useEffect, useMemo, useState } from "react";

type CommandPaletteDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title?: string;
  description?: string;
  children?: ReactNode;
};
const CommandPaletteDialog = CommandDialog as (props: CommandPaletteDialogProps) => JSX.Element;
import { useBreadcrumbItems } from "@/layout/breadcrumbs";
import ContextPanel from "@/layout/ContextPanel";
import { Link, Outlet, useLocation, useMatch, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import HelpDrawer from "@/components/HelpDrawer";
import DiagnosticsDrawer, { DiagnosticsToggleButton } from "@/components/DiagnosticsDrawer";
import JobTray from "@/components/JobTray";
import RouteFallback from "@/components/RouteFallback";
import NotificationsMenu from "@/components/NotificationsMenu";
import SkipLink from "@/components/SkipLink";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { useJobDocumentTitle } from "@/hooks/useJobDocumentTitle";
import { useFeatures } from "@/hooks/useFeatures";
import { navGroupsForFeatures, navItemForPath } from "@/layout/navConfig";
import { registerJobToastNavigation } from "@/jobs/jobToastBridge";
import { useConnectionToast } from "@/jobs/useConnectionToast";
import { useJobAction } from "@/jobs/useJobAction";
import { resetOnboardingDismissed } from "@/features/overview/SetupChecklist";
import { useShellUiStore } from "@/stores/shellUiStore";
import type { GlobalOverview, RegistrySearch } from "@/api/generated/models";
import QuickOpenDialog from "@/components/QuickOpenDialog";
import ThemeMenu from "@/theme/ThemeMenu";

export default function AppShell() {
  const navigate = useNavigate();
  const location = useLocation();
  const isNarrow = useMediaQuery("(max-width: 1023px)");
  const [cmdOpen, setCmdOpen] = useState(false);
  const [cmdSearch, setCmdSearch] = useState("");
  const [mobileNavOpen, setMobileNavOpen] = useState(false);
  const [jobTrayOpen, setJobTrayOpen] = useState(false);
  const [helpOpen, setHelpOpen] = useState(false);
  const [quickOpen, setQuickOpen] = useState(false);
  const sidebarCollapsed = useShellUiStore((s) => s.sidebarCollapsed);
  const setSidebarCollapsed = useShellUiStore((s) => s.setSidebarCollapsed);
  const setDiagnosticsOpen = useShellUiStore((s) => s.setDiagnosticsOpen);
  const collapsedGroups = useShellUiStore((s) => s.collapsedGroups);
  const toggleGroup = useShellUiStore((s) => s.toggleGroup);
  const contextOpen = useShellUiStore((s) => s.contextPanelOpen);
  const setContextOpen = useShellUiStore((s) => s.setContextPanelOpen);
  const contextWidth = useShellUiStore((s) => s.contextPanelWidth);
  const setContextWidth = useShellUiStore((s) => s.setContextPanelWidth);
  const domainMatch = useMatch("/d/:domainId/*");
  const [paletteAllDomains, setPaletteAllDomains] = useState(false);

  const syncJob = useJobAction("sync");
  const graphJob = useJobAction("graph_rebuild");
  const neoJob = useJobAction("neo4j_sync");

  const features = useFeatures();
  const navGroups = useMemo(() => navGroupsForFeatures(features), [features]);
  const paletteNavItems = useMemo(() => navGroups.flatMap((g) => g.items), [navGroups]);
  const currentNav = navItemForPath(location.pathname);
  const activeNavId = currentNav?.to ?? location.pathname;
  const crumbs = useBreadcrumbItems();
  useJobDocumentTitle(currentNav?.label);
  useConnectionToast();

  useEffect(() => {
    registerJobToastNavigation(navigate);
  }, [navigate]);

  useEffect(() => {
    setHelpOpen(false);
  }, [location.pathname]);

  const { data: health } = useQuery({
    queryKey: ["health"],
    queryFn: () => api<Record<string, unknown>>("/api/system/health"),
    refetchInterval: 15000,
  });

  const { data: registryOverview } = useQuery({
    queryKey: ["registry-overview"],
    queryFn: () => api<GlobalOverview>("/api/registry/overview"),
    refetchInterval: 30_000,
  });
  const attention = registryOverview?.needs_attention.length ?? 0;
  const paletteDomain = domainMatch && !paletteAllDomains ? domainMatch.params.domainId : undefined;
  const { data: registryHits } = useQuery({
    queryKey: ["palette-registry", cmdSearch, paletteDomain ?? ""],
    enabled: cmdOpen && cmdSearch.trim().length >= 2,
    queryFn: () =>
      api<RegistrySearch>(
        `/api/registry/search?q=${encodeURIComponent(cmdSearch.trim())}${
          paletteDomain ? `&domain_id=${encodeURIComponent(paletteDomain)}` : ""
        }`,
      ),
    staleTime: 10_000,
  });
  const { data: searchHits } = useQuery({
    queryKey: ["palette-search", cmdSearch],
    enabled: cmdOpen && cmdSearch.trim().length >= 2,
    queryFn: async () => {
      const res = await api<{ items: { kind: string; id: string; label: string }[] }>(
        `/api/search?q=${encodeURIComponent(cmdSearch.trim())}&limit=12`,
      );
      return res.items ?? [];
    },
    staleTime: 10_000,
  });

  const neo = health?.neo4j as { ok?: boolean } | undefined;
  const sched = health?.scheduler as { next_run?: string; enabled?: boolean } | undefined;
  const logPath = typeof health?.log_path === "string" ? health.log_path : undefined;

  const runSync = () => void syncJob.start();
  const runGraph = () => void graphJob.start();
  const runNeo = () => void neoJob.start();

  const topNavActions = useMemo(
    () => (
      <Stack direction="row" gap="sm" className="items-center">
        <Button
          variant="ghost"
          size="sm"
          className="hidden sm:inline-flex"
          onClick={() => setCmdOpen(true)}
          aria-label="Open command palette, Ctrl K"
        >
          <Search className="mr-1 size-4" aria-hidden />
          <span className="text-[var(--foreground-muted)]">Ctrl K</span>
        </Button>
        <JobTray open={jobTrayOpen} onOpenChange={setJobTrayOpen} />
        <DiagnosticsToggleButton />
        <NotificationsMenu />
        <ThemeMenu />
        <IconButton
          variant="ghost"
          size="sm"
          aria-label="Help"
          onClick={() => setHelpOpen(true)}
        >
          <HelpCircle className="size-4" />
        </IconButton>
      </Stack>
    ),
    [jobTrayOpen],
  );

  const badgeFor = (to: string): ReactNode => {
    if (to === "/sources" && attention > 0) {
      return (
        <span aria-label={`${attention} source${attention === 1 ? "" : "s"} need attention`}>
          {attention}
        </span>
      );
    }
    return undefined;
  };

  const renderNav = (onNavigate?: () => void) => (
    <>
      {navGroups.map((group) => {
        // A one-item group (Today, Sources, Settings) is just its item: a header with the
        // same name would repeat it and give two controls called "Today" (v6 E9).
        const single = group.items.length === 1;
        const groupCollapsible = !single && group.collapsible !== false;
        return (
          <SidebarGroup
            key={group.id}
            label={single ? undefined : group.label}
            collapsible={groupCollapsible}
            open={groupCollapsible ? !collapsedGroups.includes(group.id) : undefined}
            onOpenChange={groupCollapsible ? () => toggleGroup(group.id) : undefined}
          >
            {group.items.map((item) => {
                  const Icon = item.icon;
                  return (
                    <SidebarNavItem
                      key={item.to}
                      id={item.to}
                      href={item.to}
                      icon={<Icon className="size-4" aria-hidden />}
                      badge={badgeFor(item.to)}
                      onClick={() => {
                        navigate(item.to);
                        onNavigate?.();
                      }}
                    >
                      {item.label}
                    </SidebarNavItem>
                  );
                })}
          </SidebarGroup>
        );
      })}
    </>
  );

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "k") {
        e.preventDefault();
        setCmdOpen(true);
      }
      if ((e.ctrlKey || e.metaKey) && e.key === "p") {
        const tag = (e.target as HTMLElement | null)?.tagName;
        if (tag === "INPUT" || tag === "TEXTAREA") return;
        e.preventDefault();
        setQuickOpen(true);
      }
      if (e.key === "[" && !e.ctrlKey && !e.metaKey && !e.altKey) {
        const tag = (e.target as HTMLElement | null)?.tagName;
        if (tag === "INPUT" || tag === "TEXTAREA") return;
        setContextOpen(!useShellUiStore.getState().contextPanelOpen);
      }
      if (e.altKey && (e.key === "j" || e.key === "J")) {
        e.preventDefault();
        setJobTrayOpen((v) => !v);
      }
      if ((e.ctrlKey || e.metaKey) && e.shiftKey && (e.key === "j" || e.key === "J")) {
        e.preventDefault();
        useShellUiStore.getState().toggleDiagnostics();
      }
      if (e.key === "?" && e.shiftKey && !e.ctrlKey && !e.metaKey && !e.altKey) {
        const tag = (e.target as HTMLElement | null)?.tagName;
        if (tag === "INPUT" || tag === "TEXTAREA") return;
        e.preventDefault();
        setHelpOpen((open) => !open);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setContextOpen]);

  const mainArea = (
    <Box
      id="main"
      className="flex h-full min-h-0 min-w-0 w-full max-w-full flex-1 flex-col overflow-hidden p-[var(--space-page)]"
      role="main"
    >
      {/* Lazy pages suspend here, so the shell (nav, main landmark) stays on screen. */}
      <Suspense fallback={<RouteFallback />}>
        <Outlet />
      </Suspense>
    </Box>
  );
  const showContext =
    !isNarrow && (location.pathname.startsWith("/domains") || location.pathname.startsWith("/d/"));

  return (
    <>
      <SkipLink />
      <NotificationToaster />
      <Box className="flex h-full min-h-screen flex-col">
        <TopNav
          logo={<img src="/brand/apiripple-dark.svg" alt="" width={24} height={24} />}
          productName={APP_NAME}
          actions={topNavActions}
          contextSwitcher={
            isNarrow ? (
              <IconButton
                variant="ghost"
                size="sm"
                aria-label="Open navigation"
                onClick={() => setMobileNavOpen(true)}
              >
                <Menu className="size-4" />
              </IconButton>
            ) : (
              <Breadcrumb>
                <BreadcrumbList>
                  <BreadcrumbItem>
                    <BreadcrumbLink asChild>
                      <Link to="/">Home</Link>
                    </BreadcrumbLink>
                  </BreadcrumbItem>
                  {crumbs
                    ? crumbs.map((c, i) => (
                        <BreadcrumbItem key={`${c.label}-${i}`}>
                          {c.to && i < crumbs.length - 1 ? (
                            <BreadcrumbLink asChild>
                              <Link to={c.to}>{c.label}</Link>
                            </BreadcrumbLink>
                          ) : (
                            <BreadcrumbPage>{c.label}</BreadcrumbPage>
                          )}
                        </BreadcrumbItem>
                      ))
                    : currentNav && currentNav.to !== "/" ? (
                        <BreadcrumbItem>
                          <BreadcrumbPage>{currentNav.label}</BreadcrumbPage>
                        </BreadcrumbItem>
                      ) : null}
                </BreadcrumbList>
              </Breadcrumb>
            )
          }
        />
        <Box className="flex min-h-0 flex-1">
          {!isNarrow ? (
            <nav aria-label="Primary">
            <Sidebar
              className="shrink-0"
              activeItemId={activeNavId}
              onItemSelect={(id: string) => navigate(id)}
              collapsed={sidebarCollapsed}
              onCollapsedChange={setSidebarCollapsed}
            >
              <SidebarHeader>
                <Typography variant="label">{APP_NAME}</Typography>
              </SidebarHeader>
              <SidebarContent>{renderNav()}</SidebarContent>
              <SidebarFooter>
                <Button
                  variant="solid"
                  size="sm"
                  className="w-full"
                  onClick={runSync}
                  disabled={syncJob.isStarting}
                  aria-busy={syncJob.isStarting}
                >
                  Run sync
                </Button>
              </SidebarFooter>
            </Sidebar>
            </nav>
          ) : null}
          {showContext && contextOpen ? (
            <>
              <ContextPanel
                width={contextWidth}
                onResize={setContextWidth}
                onCollapse={() => setContextOpen(false)}
              />
              {mainArea}
            </>
          ) : (
            <>
              {showContext ? (
                <Button
                  variant="ghost"
                  size="sm"
                  className="self-start"
                  aria-label="Show the domain panel ([)"
                  onClick={() => setContextOpen(true)}
                >
                  <ChevronRight className="size-4" aria-hidden />
                </Button>
              ) : null}
              {mainArea}
            </>
          )}
        </Box>
        <DiagnosticsDrawer logPath={logPath} />
        <StatusBar>
          <StatusBarItem label={<Status variant={health ? "success" : "warning"}>API</Status>} />
          {features.neo4j ? (
            <StatusBarItem label={<Status variant={neo?.ok ? "success" : "inactive"}>Neo4j</Status>} />
          ) : null}
          <StatusBarItem
            label={`Schedule: ${sched?.enabled ? sched.next_run ?? "on" : "off"}`}
          />
        </StatusBar>
      </Box>

      <Sheet open={mobileNavOpen} onOpenChange={setMobileNavOpen}>
        <SheetContent side="left" className="w-72 p-0">
          <Sidebar
            className="h-full border-0"
            activeItemId={activeNavId}
            onItemSelect={(id: string) => {
              navigate(id);
              setMobileNavOpen(false);
            }}
            collapsible={false}
          >
            <SidebarHeader>
              <Typography variant="label">Navigation</Typography>
            </SidebarHeader>
            <SidebarContent>{renderNav(() => setMobileNavOpen(false))}</SidebarContent>
          </Sidebar>
        </SheetContent>
      </Sheet>

      <HelpDrawer
        open={helpOpen}
        onOpenChange={setHelpOpen}
        onShowDiagnostics={() => {
          setHelpOpen(false);
          setDiagnosticsOpen(true);
        }}
        onShowSetup={() => {
          resetOnboardingDismissed();
          setHelpOpen(false);
          navigate("/");
        }}
      />

      <QuickOpenDialog open={quickOpen} onOpenChange={setQuickOpen} />

      <CommandPaletteDialog
        open={cmdOpen}
        onOpenChange={setCmdOpen}
        title="Command palette"
        description="Navigate and search"
      >
        <CommandInput
          placeholder="Navigate, run actions, or search entities…"
          value={cmdSearch}
          onValueChange={setCmdSearch}
        />
        {domainMatch ? (
          <div className="flex items-center gap-2 px-3 py-1 text-sm">
            <span>
              Searching {paletteAllDomains ? "all domains" : `in ${domainMatch.params.domainId}`}
            </span>
            <Button
              size="sm"
              variant="outline"
              aria-pressed={paletteAllDomains}
              onClick={() => setPaletteAllDomains((v) => !v)}
            >
              All domains
            </Button>
          </div>
        ) : null}
        <CommandList>
          <CommandEmpty>No results.</CommandEmpty>
          <CommandGroup heading="Navigate">
            {paletteNavItems.map((n) => (
              <CommandItem
                key={n.to}
                onSelect={() => {
                  navigate(n.to);
                  setCmdOpen(false);
                  setCmdSearch("");
                }}
              >
                {n.label}
              </CommandItem>
            ))}
          </CommandGroup>
          <CommandGroup heading="Actions">
            <CommandItem onSelect={() => { runSync(); setCmdOpen(false); }}>Run sync</CommandItem>
            {features.graph ? (
              <CommandItem onSelect={() => { runGraph(); setCmdOpen(false); }}>
                Rebuild knowledge graph
              </CommandItem>
            ) : null}
            {features.neo4j ? (
              <CommandItem onSelect={() => { runNeo(); setCmdOpen(false); }}>Publish to Neo4j</CommandItem>
            ) : null}
          </CommandGroup>
          {(registryHits?.sources ?? []).length > 0 ? (
            <CommandGroup heading="Sources">
              {(registryHits?.sources ?? []).map((src) => (
                <CommandItem
                  key={src.id}
                  onSelect={() => {
                    navigate(`/d/${src.domain_id}/s/${src.id}`);
                    setCmdOpen(false);
                    setCmdSearch("");
                  }}
                >
                  {src.display_name}
                </CommandItem>
              ))}
            </CommandGroup>
          ) : null}
          {(registryHits?.documents ?? []).length > 0 ? (
            <CommandGroup heading="Documents">
              {(registryHits?.documents ?? []).map((doc) => (
                <CommandItem
                  key={doc.page_id}
                  onSelect={() => {
                    navigate(`/d/${doc.domain_id}/s/${doc.source_id}/documents`);
                    setCmdOpen(false);
                    setCmdSearch("");
                  }}
                >
                  {doc.display_name ?? doc.page_id}
                </CommandItem>
              ))}
            </CommandGroup>
          ) : null}
          {(searchHits ?? []).length > 0 ? (
            <CommandGroup heading="Entities">
              {(searchHits ?? []).map((hit) => (
                <CommandItem
                  key={`${hit.kind}-${hit.id}`}
                  onSelect={() => {
                    navigate(`/explore/graph?focus=${encodeURIComponent(hit.id)}`);
                    setCmdOpen(false);
                    setCmdSearch("");
                  }}
                >
                  {hit.label} ({hit.kind})
                </CommandItem>
              ))}
            </CommandGroup>
          ) : null}
        </CommandList>
      </CommandPaletteDialog>
    </>
  );
}
