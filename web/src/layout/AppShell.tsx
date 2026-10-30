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
import { HelpCircle, Menu, Search } from "lucide-react";
import type { ReactNode } from "react";
import { useEffect, useMemo, useState } from "react";

type CommandPaletteDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title?: string;
  description?: string;
  children?: ReactNode;
};
const CommandPaletteDialog = CommandDialog as (props: CommandPaletteDialogProps) => JSX.Element;
import { useBreadcrumbItems } from "@/layout/breadcrumbs";
import { Link, Outlet, useLocation, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api } from "@/api/client";
import HelpDrawer from "@/components/HelpDrawer";
import JobTray from "@/components/JobTray";
import NotificationsMenu from "@/components/NotificationsMenu";
import SkipLink from "@/components/SkipLink";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { useJobDocumentTitle } from "@/hooks/useJobDocumentTitle";
import { useFeatures } from "@/hooks/useFeatures";
import { ALL_NAV_ITEMS, navGroupsForFeatures, navItemForPath } from "@/layout/navConfig";
import { registerJobToastNavigation } from "@/jobs/jobToastBridge";
import { useConnectionToast } from "@/jobs/useConnectionToast";
import { useJobAction } from "@/jobs/useJobAction";
import { resetOnboardingDismissed } from "@/features/overview/SetupChecklist";
import { useShellUiStore } from "@/stores/shellUiStore";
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

  const syncJob = useJobAction("sync");
  const graphJob = useJobAction("graph_rebuild");
  const neoJob = useJobAction("neo4j_sync");

  const features = useFeatures();
  const navGroups = useMemo(() => navGroupsForFeatures(features), [features]);
  const currentNav = navItemForPath(location.pathname);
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

  const renderNav = (onNavigate?: () => void) => (
    <>
      {navGroups.map((group) => (
        <SidebarGroup key={group.id} label={group.label}>
          {group.items.map((item) => {
            const Icon = item.icon;
            return (
              <SidebarNavItem
                key={item.to}
                id={item.to}
                href={item.to}
                icon={<Icon className="size-4" aria-hidden />}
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
      ))}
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
      if (e.altKey && (e.key === "j" || e.key === "J")) {
        e.preventDefault();
        setJobTrayOpen((v) => !v);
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
  }, []);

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
              activeItemId={location.pathname}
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
          <Box
            id="main"
            className="flex min-h-0 min-w-0 w-full max-w-full flex-1 flex-col overflow-hidden p-[var(--space-page)]"
            role="main"
          >
            <Outlet />
          </Box>
        </Box>
        <StatusBar>
          <StatusBarItem label={<Status variant={health ? "success" : "warning"}>API</Status>} />
          <StatusBarItem label={<Status variant={neo?.ok ? "success" : "inactive"}>Neo4j</Status>} />
          <StatusBarItem
            label={`Schedule: ${sched?.enabled ? sched.next_run ?? "on" : "off"}`}
          />
        </StatusBar>
      </Box>

      <Sheet open={mobileNavOpen} onOpenChange={setMobileNavOpen}>
        <SheetContent side="left" className="w-72 p-0">
          <Sidebar
            className="h-full border-0"
            activeItemId={location.pathname}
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
        <CommandList>
          <CommandEmpty>No results.</CommandEmpty>
          <CommandGroup heading="Navigate">
            {ALL_NAV_ITEMS.map((n) => (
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
            <CommandItem onSelect={() => { runGraph(); setCmdOpen(false); }}>Rebuild knowledge graph</CommandItem>
            <CommandItem onSelect={() => { runNeo(); setCmdOpen(false); }}>Publish to Neo4j</CommandItem>
          </CommandGroup>
          {(searchHits ?? []).length > 0 ? (
            <CommandGroup heading="Entities">
              {(searchHits ?? []).map((hit) => (
                <CommandItem
                  key={`${hit.kind}-${hit.id}`}
                  onSelect={() => {
                    navigate(`/graph?focus=${encodeURIComponent(hit.id)}`);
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
