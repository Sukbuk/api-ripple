// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { sanitizeVaultHtml } from "./sanitizeHtml";

describe("sanitizeVaultHtml", () => {
  it("strips script tags and javascript: links", () => {
    const dirty = '<p>ok</p><script>alert(1)</script><a href="javascript:alert(1)">x</a>';
    const clean = sanitizeVaultHtml(dirty);
    expect(clean).not.toContain("<script");
    expect(clean).not.toContain("javascript:");
  });
});
