// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import FileTree, { VAULT_TREE_PENDING_PREFIX } from "@/ui/adapters/FileTree";

describe("FileTree placeholders", () => {
  it("shows chevron for unloaded folder via pending child", () => {
    const onSelectPath = vi.fn();
    render(
      <FileTree
        nodes={[{ id: "APS", path: "APS", label: "APS", kind: "folder", children: [] }]}
        expanded={["APS"]}
        onSelectPath={onSelectPath}
      />,
    );
    expect(screen.getByText("Loading…")).toBeTruthy();
    screen.getByText("Loading…").click();
    expect(onSelectPath).not.toHaveBeenCalledWith(`${VAULT_TREE_PENDING_PREFIX}:APS`);
  });
});
