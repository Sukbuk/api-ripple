import { QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { createQueryClient } from "@/api/queryClient";
import RouteErrorBoundary from "@/components/RouteErrorBoundary";
import ChangesPage from "@/features/changes/ChangesPage";
import CypherPage from "@/features/cypher/CypherPage";
import GraphExplorerPage from "@/features/graph/GraphExplorerPage";
import JobsPage from "@/features/jobs/JobsPage";
import OntologyPage from "@/features/ontology/OntologyPage";
import OverviewPage from "@/features/overview/OverviewPage";
import SearchPage from "@/features/search/SearchPage";
import SchedulePage from "@/features/schedule/SchedulePage";
import SettingsPage from "@/features/settings/SettingsPage";
import SourcesPage from "@/features/sources/SourcesPage";
import JobEventsProvider from "@/jobs/JobEventsProvider";
import AppShell from "@/layout/AppShell";
import NotFoundPage from "@/pages/NotFoundPage";
import AppThemeProvider from "@/theme/AppThemeProvider";

const queryClient = createQueryClient();

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AppThemeProvider>
        <JobEventsProvider>
          <BrowserRouter>
            <RouteErrorBoundary>
              <Routes>
                <Route element={<AppShell />}>
                  <Route index element={<OverviewPage />} />
                  <Route path="graph" element={<GraphExplorerPage />} />
                  <Route path="cypher" element={<CypherPage />} />
                  <Route path="ontology" element={<OntologyPage />} />
                  <Route path="changes" element={<ChangesPage />} />
                  <Route path="search" element={<SearchPage />} />
                  <Route path="jobs" element={<JobsPage />} />
                  <Route path="schedule" element={<SchedulePage />} />
                  <Route path="sources" element={<SourcesPage />} />
                  <Route path="settings" element={<SettingsPage />} />
                  <Route path="*" element={<NotFoundPage />} />
                </Route>
              </Routes>
            </RouteErrorBoundary>
          </BrowserRouter>
        </JobEventsProvider>
      </AppThemeProvider>
    </QueryClientProvider>
  );
}
