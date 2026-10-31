import { QueryClientProvider } from "@tanstack/react-query";
import { Suspense } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { createQueryClient } from "@/api/queryClient";
import RouteErrorBoundary from "@/components/RouteErrorBoundary";
import JobEventsProvider from "@/jobs/JobEventsProvider";
import AppShell from "@/layout/AppShell";
import { BreadcrumbProvider } from "@/layout/breadcrumbs";
import NotFoundPage from "@/pages/NotFoundPage";
import {
  ActivityRedirect,
  ActivityScheduleRedirect,
  ExploreRedirect,
  LibraryRedirect,
} from "@/routes/legacyRedirects";
import {
  AddDomainPage,
  AddSourcePage,
  ChangesPage,
  InboxPage,
  CypherPage,
  DomainPage,
  DomainsIndexPage,
  GraphExplorerPage,
  LinksPage,
  JobsPage,
  OntologyPage,
  OverviewPage,
  PostmanBuilderPage,
  PostmanListPage,
  RunsPage,
  SchedulePage,
  SearchPage,
  SettingsPage,
  SourcePage,
  SourcesPage,
  VaultWorkspacePage,
} from "@/routes/lazyPages";
import { SkeletonItem, Stack } from "@adsk/weave-shadcn";
import AppThemeProvider from "@/theme/AppThemeProvider";

const queryClient = createQueryClient();

function RouteFallback() {
  return (
    <div className="p-[var(--space-page)]" role="status" aria-label="Loading page">
      <Stack gap="md">
        <SkeletonItem className="h-8 w-48" />
        <SkeletonItem className="h-32 w-full" />
      </Stack>
    </div>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AppThemeProvider>
        <JobEventsProvider>
          <BrowserRouter>
            <BreadcrumbProvider>
            <RouteErrorBoundary>
              <Suspense fallback={<RouteFallback />}>
                <Routes>
                  <Route element={<AppShell />}>
                    <Route index element={<OverviewPage />} />
                    <Route path="domains" element={<DomainsIndexPage />} />
                    <Route path="domains/new" element={<AddDomainPage />} />
                    <Route path="d/:domainId/sources/new" element={<AddSourcePage />} />
                    <Route path="runs" element={<RunsPage />} />
                    <Route path="runs/:runId" element={<RunsPage />} />
                    <Route path="d/:domainId" element={<DomainPage />} />
                    <Route path="d/:domainId/s/:sourceId" element={<SourcePage />} />
                    <Route path="d/:domainId/s/:sourceId/:tab" element={<SourcePage />} />
                    <Route path="library/*" element={<LibraryRedirect />} />
                    <Route path="activity" element={<ActivityRedirect />} />
                    <Route path="activity/schedule" element={<ActivityScheduleRedirect />} />
                    <Route path="vault/*" element={<VaultWorkspacePage />} />
                    <Route path="explore/links" element={<LinksPage />} />
                    <Route path="explore/graph" element={<GraphExplorerPage />} />
                    <Route path="explore/cypher" element={<CypherPage />} />
                    <Route path="explore/ontology" element={<OntologyPage />} />
                    <Route path="explore/search" element={<SearchPage />} />
                    <Route path="links" element={<ExploreRedirect to="/explore/links" />} />
                    <Route path="graph" element={<ExploreRedirect to="/explore/graph" />} />
                    <Route path="cypher" element={<ExploreRedirect to="/explore/cypher" />} />
                    <Route path="ontology" element={<ExploreRedirect to="/explore/ontology" />} />
                    <Route path="search" element={<ExploreRedirect to="/explore/search" />} />
                    <Route path="changes" element={<ChangesPage />} />
                    <Route path="inbox" element={<InboxPage />} />
                    <Route path="postman" element={<PostmanListPage />} />
                    <Route path="postman/new" element={<PostmanBuilderPage />} />
                    <Route path="postman/:id" element={<PostmanBuilderPage />} />
                    <Route path="jobs" element={<JobsPage />} />
                    <Route path="schedule" element={<SchedulePage />} />
                    <Route path="sources" element={<SourcesPage />} />
                    <Route path="settings" element={<SettingsPage />} />
                    <Route path="*" element={<NotFoundPage />} />
                  </Route>
                </Routes>
              </Suspense>
            </RouteErrorBoundary>
            </BreadcrumbProvider>
          </BrowserRouter>
        </JobEventsProvider>
      </AppThemeProvider>
    </QueryClientProvider>
  );
}
