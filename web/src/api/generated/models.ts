/** Named aliases over the generated schema. Do not hand-write response shapes here. */
import type { components } from "./schema";

type S = components["schemas"];

export type ChangeDetail = S["ChangeDetail"];
export type ChangeRecord = S["ChangeRecord"];
export type ChangesPage = S["ChangesPage"];
export type ChangesSummary = S["ChangesSummary"];
export type PageVersion = S["PageVersion"];
export type PageVersions = S["PageVersions"];
export type PageVersionDiff = S["PageVersionDiff"];
export type SourceRecord = S["SourceRecord"];
export type ResolveTargetResponse = S["ResolveTargetResponse"];
export type JobRecord = S["JobRecord"];
export type VaultTreeNode = S["VaultTreeNode"];
export type VaultTreeResponse = S["VaultTreeResponse"];
export type VaultResolvedLink = S["VaultResolvedLink"];
export type VaultFile = S["VaultFile"];
export type VaultConflictList = S["VaultConflictList"];
export type SyncQueued = S["SyncQueued"];
export type SyncSkip = S["SyncSkip"];
export type FireTime = S["FireTime"];
export type SchedulePreview = S["SchedulePreview"];
export type SchedulePreviewRequest = S["SchedulePreviewRequest"];
export type EffectiveScheduleRecord = S["EffectiveScheduleRecord"];
export type DomainRecord = S["DomainRecord"];
export type RegistrySourceRecord = S["RegistrySourceRecord"];
export type TargetRecord = S["TargetRecord"];
export type DomainOverview = S["DomainOverview"];
export type SourceOverview = S["SourceOverview"];
export type SourceSummary = S["SourceSummary"];
export type RunSummary = S["RunSummary"];
export type SourcePreview = S["SourcePreview"];
export type DocumentsPage = S["DocumentsPage"];
export type DocumentRow = S["DocumentRow"];
export type RunRow = S["RunRow"];
export type RunDetail = S["RunDetail"];
export type GlobalOverview = S["GlobalOverview"];
export type RegistrySearch = S["RegistrySearch"];
export type DriftReport = S["DriftReport"];
export type AdapterInfo = S["AdapterInfo"];
export type DiscoverySettings = S["DiscoverySettings"];
export type DiscoveryStatus = S["DiscoveryStatus"];
export type ScanReport = S["ScanReport"];
export type SourceCandidateRecord = S["SourceCandidateRecord"];

// Postman collection builder (A9)
export type PostmanSpec = S["CollectionSpec"];
export type PostmanVariableSpec = S["VariableSpec"];
export type PostmanEndpoint = S["PostmanEndpointRow"];
export type PostmanEndpointPage = S["PostmanEndpointPage"];
export type PostmanListRow = S["PostmanCollectionRow"];
export type PostmanSaved = S["PostmanSavedCollection"];
export type PostmanItemState = S["PostmanSavedItem"]["state"];
export type PostmanVariableRow = S["PostmanVariableRow"];
export type PostmanPreview = S["PostmanPreviewResult"];
