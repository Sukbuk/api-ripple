import { beforeEach, describe, expect, it } from "vitest";
import { useVaultDraftsStore } from "./vaultDraftsStore";

describe("vaultDraftsStore", () => {
  beforeEach(() => {
    useVaultDraftsStore.setState({ byPath: {} });
  });

  it("tracks dirty state against server base", () => {
    const { setFromServer, setDraft, isDirty } = useVaultDraftsStore.getState();
    setFromServer("a.md", "hello", "e1");
    expect(isDirty("a.md")).toBe(false);
    setDraft("a.md", "hello world");
    expect(isDirty("a.md")).toBe(true);
  });

  it("does not overwrite dirty draft on server refresh", () => {
    const { setFromServer, setDraft, getDraft } = useVaultDraftsStore.getState();
    setFromServer("a.md", "v1", "e1");
    setDraft("a.md", "edited");
    setFromServer("a.md", "v2", "e2");
    expect(getDraft("a.md")).toBe("edited");
  });
});
