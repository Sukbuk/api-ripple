import { describe, expect, it } from "vitest";
import type { CmsRecord, CmsStatus } from "@/features/cms/api";
import { needsAcknowledgement, nextAction } from "@/features/cms/pipeline";

function record(over: Partial<CmsRecord> = {}): CmsRecord {
  return {
    id: 1,
    kind: "preview",
    status: "completed",
    started_at: "2026-11-30T00:00:00Z",
    finished_at: "2026-11-30T00:01:00Z",
    bundle_run_id: 1,
    manifest_sha256: "m",
    files_added: 1,
    files_changed: 0,
    breaking_count: 0,
    unmapped_count: 0,
    acknowledged: false,
    summary: {},
    pr_markdown: "",
    actor: "ui",
    error_code: null,
    error_message: null,
    ...over,
  };
}

function status(over: Partial<CmsStatus> = {}): CmsStatus {
  return { configured: true, busy: false, lastPreview: null, lastPush: null, ...over };
}

describe("nextAction", () => {
  it("asks to connect when nothing is configured", () => {
    expect(nextAction(status({ configured: false }))).toBe("connect");
    expect(nextAction(undefined)).toBe("connect");
  });

  it("reports busy while a job runs", () => {
    expect(nextAction(status({ busy: true }))).toBe("busy");
  });

  it("asks for a preview when there is none or the last one did not complete", () => {
    expect(nextAction(status())).toBe("preview");
    expect(nextAction(status({ lastPreview: record({ status: "failed" }) }))).toBe("preview");
  });

  it("offers a push when a completed preview has changes", () => {
    expect(nextAction(status({ lastPreview: record({ files_changed: 3 }) }))).toBe("review-push");
  });

  it("suggests committing when a completed preview has no changes", () => {
    expect(nextAction(status({ lastPreview: record({ files_added: 0, files_changed: 0 }) }))).toBe(
      "commit",
    );
  });
});

describe("needsAcknowledgement", () => {
  it("is true when there are breaking changes or unmapped sources", () => {
    expect(needsAcknowledgement(record({ breaking_count: 2 }))).toBe(true);
    expect(needsAcknowledgement(record({ unmapped_count: 1 }))).toBe(true);
  });
  it("is false for a clean preview", () => {
    expect(needsAcknowledgement(record())).toBe(false);
    expect(needsAcknowledgement(null)).toBe(false);
  });
});
