import { QueryClientProvider } from "@tanstack/react-query";
import { Suspense } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { createQueryClient } from "@/api/queryClient";
import RouteErrorBoundary from "@/components/RouteErrorBoundary";
import RouteFallback from "@/components/RouteFallback";
import JobEventsProvider from "@/jobs/JobEventsProvider";
import AppShell from "@/layout/AppShell";
import { BreadcrumbProvider } from "@/layout/breadcrumbs";
import NotFoundPage from "@/pages/NotFoundPage";
import {
  ActivityRedirect,
  ActivityScheduleRedirect,
  ChangesRedirect,
  DomainsRedirect,
  ExploreRedirect,
  InboxRedirect,
  JobsRedirect,
  RunsRedirect,
  ScheduleRedirect,
  VaultRedirect,
} from "@/routes/legacyRedirects";
import {
  AddDomainPage,
  AddSourcePage,
  CypherPage,
  DomainPage,
  GraphExplorerPage,
  LinksPage,
  OntologyPage,
  CoachingBuilderPage,
  CoachingListPage,
  PipelinePage,
  PostmanBuilderPage,
  PostmanListPage,
  RunsPage,
  SearchPage,
  SettingsPage,
  SourcePage,
  SourcesPage,
  TodayPage,
  VaultWorkspacePage,
} from "@/routes/lazyPages";
import AppThemeProvider from "@/theme/AppThemeProvider";

const queryClient = createQueryClient();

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
                    <Route index element={<TodayPage />} />
                    <Route path="domains" element={<DomainsRedirect />} />
                    <Route path="domains/new" element={<AddDomainPage />} />
                    <Route path="d/:domainId/sources/new" element={<AddSourcePage />} />
                    <Route path="runs" element={<RunsRedirect />} />
                    <Route path="runs/:runId" element={<RunsPage />} />
                    <Route path="d/:domainId" element={<DomainPage />} />
                    <Route path="d/:domainId/s/:sourceId" element={<SourcePage />} />
                    <Route path="d/:domainId/s/:sourceId/:tab" element={<SourcePage />} />
                    <Route path="library/*" element={<VaultWorkspacePage />} />
                    <Route path="vault/*" element={<VaultRedirect />} />
                    <Route path="activity" element={<ActivityRedirect />} />
                    <Route path="activity/schedule" element={<ActivityScheduleRedirect />} />
                    <Route path="explore" element={<ExploreRedirect to="/explore/links" />} />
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
                    <Route path="changes" element={<ChangesRedirect />} />
                    <Route path="inbox" element={<InboxRedirect />} />
                    <Route path="postman" element={<PostmanListPage />} />
                    <Route path="postman/new" element={<PostmanBuilderPage />} />
                    <Route path="postman/:id" element={<PostmanBuilderPage />} />
                    <Route path="coaching" element={<CoachingListPage />} />
                    <Route path="coaching/new" element={<CoachingBuilderPage />} />
                    <Route path="coaching/:id" element={<CoachingBuilderPage />} />
                    <Route path="jobs" element={<JobsRedirect />} />
                    <Route path="schedule" element={<ScheduleRedirect />} />
                    <Route path="settings/schedule" element={<Navigate to="/settings#schedule" replace />} />
                    <Route path="sources" element={<SourcesPage />} />
                    <Route path="pipeline" element={<PipelinePage />} />
                    <Route path="pipeline/:tab" element={<PipelinePage />} />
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
