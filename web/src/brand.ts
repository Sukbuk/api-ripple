/** Single source of truth for the product name and persisted identifiers (plan v4 BR-2). */
export const APP_NAME = "APIRipple";
export const APP_SLUG = "apiripple";
export const TAGLINE = "Know what changed. Follow the connections.";

export const API_TOKEN_HEADER = "X-APIRipple-Token";

/** Browser storage keys. `legacy` is read once by migrateStorageKeys (BR-10). */
export const STORAGE_KEYS = {
  theme: { key: "apiripple-theme", legacy: "tas-sync-theme" },
  cypherHistory: { key: "apiripple-cypher-history", legacy: "tas-sync-cypher-history" },
  overviewAlertsDismissed: {
    key: "apiripple-overview-alerts-dismissed",
    legacy: "tas-sync-overview-alerts-dismissed",
  },
  onboardingDismissed: { key: "apiripple-onboarding-dismissed", legacy: "tas-sync-onboarding-dismissed" },
  sseLeaderTab: { key: "apiripple-sse-leader-tab", legacy: "tas-sync-sse-leader-tab" },
  graphView: { key: "apiripple-graph-view-v1", legacy: "tas-graph-view-v1" },
  shellUi: { key: "apiripple-shell-ui-v2", legacy: "tas-shell-ui-v2" },
  vaultTabs: { key: "apiripple-vault-tabs-v1", legacy: "tas-vault-tabs-v1" },
} as const;

export const SSE_CHANNEL = "apiripple-sse-v1";
export const TAB_ID_KEY = "apiripple-tab-id";
