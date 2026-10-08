import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import AppShell from "@/layout/AppShell";
import ChangesPage from "@/features/changes/ChangesPage";
import CypherPage from "@/features/cypher/CypherPage";
import GraphExplorerPage from "@/features/graph/GraphExplorerPage";
import JobsPage from "@/features/jobs/JobsPage";
import OntologyPage from "@/features/ontology/OntologyPage";
import OverviewPage from "@/features/overview/OverviewPage";
import SchedulePage from "@/features/schedule/SchedulePage";
import SettingsPage from "@/features/settings/SettingsPage";
import SourcesPage from "@/features/sources/SourcesPage";

const queryClient = new QueryClient();

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Routes>
          <Route element={<AppShell />}>
            <Route index element={<OverviewPage />} />
            <Route path="graph" element={<GraphExplorerPage />} />
            <Route path="cypher" element={<CypherPage />} />
            <Route path="ontology" element={<OntologyPage />} />
            <Route path="changes" element={<ChangesPage />} />
            <Route path="jobs" element={<JobsPage />} />
            <Route path="schedule" element={<SchedulePage />} />
            <Route path="sources" element={<SourcesPage />} />
            <Route path="settings" element={<SettingsPage />} />
          </Route>
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
  );
}
