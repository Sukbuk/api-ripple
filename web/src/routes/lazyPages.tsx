import { lazy } from "react";

export const OverviewPage = lazy(() => import("@/features/overview/OverviewPage"));
export const TodayPage = lazy(() => import("@/features/today/TodayPage"));
export const PostmanListPage = lazy(() => import("@/features/postman/PostmanListPage"));
export const PostmanBuilderPage = lazy(() => import("@/features/postman/PostmanBuilderPage"));
export const CoachingListPage = lazy(() => import("@/features/coaching/CoachingListPage"));
export const CoachingBuilderPage = lazy(() => import("@/features/coaching/CoachingBuilderPage"));
export const InboxPage = lazy(() => import("@/features/inbox/InboxPage"));
export const ChangesPage = lazy(() => import("@/features/changes/ChangesPage"));
export const JobsPage = lazy(() => import("@/features/jobs/JobsPage"));
export const SearchPage = lazy(() => import("@/features/search/SearchPage"));
export const SchedulePage = lazy(() => import("@/features/schedule/SchedulePage"));
export const SourcesPage = lazy(() => import("@/features/sources/SourcesPage"));
export const PipelinePage = lazy(() => import("@/features/cms/PipelinePage"));
export const SettingsPage = lazy(() => import("@/features/settings/SettingsPage"));
export const VaultWorkspacePage = lazy(() => import("@/features/vault/VaultWorkspacePage"));

export const DomainPage = lazy(() => import("@/features/registry/DomainPage"));
export const DomainsIndexPage = lazy(() =>
  import("@/features/registry/DomainPage").then((m) => ({ default: m.DomainsIndexPage })),
);
export const AddDomainPage = lazy(() => import("@/features/registry/AddDomainPage"));
export const AddSourcePage = lazy(() => import("@/features/registry/AddSourcePage"));
export const RunsPage = lazy(() => import("@/features/registry/RunsPage"));
export const SourcePage = lazy(() => import("@/features/registry/SourcePage"));

export const LinksPage = lazy(() => import("@/features/links/LinksPage"));
export const GraphExplorerPage = lazy(() => import("@/features/graph/GraphExplorerPage"));
export const CypherPage = lazy(() => import("@/features/cypher/CypherPage"));
export const OntologyPage = lazy(() => import("@/features/ontology/OntologyPage"));
