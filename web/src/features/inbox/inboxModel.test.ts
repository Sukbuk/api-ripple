// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import type { InboxItem } from "@/api/endpoints";
import { evidenceText, isTypingTarget, keyAction, moveSelection, weaveRisk } from "./inboxModel";

const item = (id: number, extra: Partial<InboxItem> = {}): InboxItem => ({
  id, run_id: 1, page_key: `k${id}`, page_id: null, change_type: "endpoint", display_name: null,
  portal_url: null, source_id: null, operation: null, technical_risk: "unknown", risk_label: "",
  risk_basis: null, detector: null, review_status: "new", review_reason: null, insight_note: null,
  before_no: null, after_no: null, evidence_available: false, detail: {}, ...extra,
});

describe("inbox model", () => {
  it("maps the API risk words to the weave badge", () => {
    expect(weaveRisk("potential_breaking")).toBe("potential");
    expect(weaveRisk("non_breaking")).toBe("compatible");
    expect(weaveRisk("docs_only")).toBe("docs");
    expect(weaveRisk("anything else")).toBe("unknown");
  });

  it("binds j k s r d i o and ignores modified keys", () => {
    const base = { ctrlKey: false, metaKey: false, altKey: false };
    expect(keyAction({ key: "j", ...base })).toBe("next");
    expect(keyAction({ key: "D", ...base })).toBe("dismiss");
    expect(keyAction({ key: "x", ...base })).toBeNull();
    expect(keyAction({ key: "r", ...base, ctrlKey: true })).toBeNull();
  });

  it("moves within the list and stops at the ends", () => {
    const items = [item(1), item(2), item(3)];
    expect(moveSelection(items, null, 1)).toBe(1);
    expect(moveSelection(items, 1, 1)).toBe(2);
    expect(moveSelection(items, 3, 1)).toBe(3);
    expect(moveSelection(items, 1, -1)).toBe(1);
    expect(moveSelection([], 1, 1)).toBeNull();
  });

  it("says Evidence unavailable unless both versions are stored", () => {
    expect(evidenceText(item(1))).toBe("Evidence unavailable");
    expect(evidenceText(item(1, { evidence_available: true, before_no: 3, after_no: 4 }))).toBe("Version 3 to 4");
  });
});

describe("typing targets", () => {
  it("treats fields and dropdowns as owners of the keyboard, but not plain buttons", () => {
    const make = (html: string) => {
      const host = document.createElement("div");
      host.innerHTML = html;
      document.body.append(host);
      return host.firstElementChild as HTMLElement;
    };
    expect(isTypingTarget(make("<input />"))).toBe(true);
    expect(isTypingTarget(make('<button role="combobox">Risk</button>'))).toBe(true);
    expect(isTypingTarget(make('<div role="listbox"><span>a</span></div>').firstElementChild as HTMLElement)).toBe(true);
    expect(isTypingTarget(make("<button>Save</button>"))).toBe(false);
    expect(isTypingTarget(null)).toBe(false);
  });
});
