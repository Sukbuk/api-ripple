/** @vitest-environment jsdom */
import { beforeEach, describe, expect, it } from "vitest";
import {
  dismissOverviewAlert,
  isOverviewAlertDismissed,
  loadOverviewAlertDismissedKeys,
} from "@/features/overview/overviewAlertDismiss";

const STORAGE_KEY = "tas-sync-overview-alerts-dismissed";

describe("overviewAlertDismiss", () => {
  beforeEach(() => {
    localStorage.removeItem(STORAGE_KEY);
  });

  it("persists dismiss keys", () => {
    expect(isOverviewAlertDismissed("neo4j-offline")).toBe(false);
    dismissOverviewAlert("neo4j-offline");
    expect(isOverviewAlertDismissed("neo4j-offline")).toBe(true);
    expect(loadOverviewAlertDismissedKeys()).toEqual(["neo4j-offline"]);
    dismissOverviewAlert("neo4j-offline");
    expect(loadOverviewAlertDismissedKeys()).toEqual(["neo4j-offline"]);
  });
});
