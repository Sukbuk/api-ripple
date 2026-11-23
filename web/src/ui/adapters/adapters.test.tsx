// @vitest-environment jsdom
import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { DiffView } from "@adsk/weave-shadcn";
import FileTree from "@/ui/adapters/FileTree";
import MarkdownEditor from "@/ui/adapters/MarkdownEditor";
import MarkdownPreview from "@/ui/adapters/MarkdownPreview";

vi.mock("@adsk/weave-shadcn", async () => {
  const actual = await vi.importActual<typeof import("@adsk/weave-shadcn")>("@adsk/weave-shadcn");
  return {
    ...actual,
    TreeView: ({ nodes, onSelect }: { nodes: { id: string; label: string }[]; onSelect?: (id: string) => void }) => (
      <ul>
        {nodes.map((n) => (
          <li key={n.id}>
            <button type="button" onClick={() => onSelect?.(n.id)}>{n.label}</button>
          </li>
        ))}
      </ul>
    ),
  };
});

// Unmount so MarkdownPreview's async highlight.js load is cancelled before jsdom is torn down.
afterEach(cleanup);

describe("ui adapters", () => {
  it("MarkdownPreview renders body", () => {
    render(<MarkdownPreview markdown="# Hello" />);
    expect(screen.getByRole("heading", { name: "Hello" })).toBeTruthy();
  });

  it("MarkdownPreview sanitizes script injection", () => {
    const { container } = render(
      <MarkdownPreview markdown={'# Safe\n\n<script>alert("x")</script>'} />,
    );
    expect(container.querySelector("script")).toBeNull();
  });

  it("MarkdownEditor forwards value", () => {
    const onChange = vi.fn();
    render(<MarkdownEditor value="a" onChange={onChange} />);
    const el = screen.getByRole("textbox") as HTMLTextAreaElement;
    expect(el.value).toBe("a");
  });

  it("DiffView lists semantic items", () => {
    render(
      <DiffView
        items={[{ category: "body", message: "field removed", severity: "breaking" }]}
      />,
    );
    expect(screen.getByText("field removed")).toBeTruthy();
  });

  it("FileTree calls onSelectPath", () => {
    const onSelectPath = vi.fn();
    render(
      <FileTree
        nodes={[{ id: "a/b.md", path: "a/b.md", label: "b.md", kind: "note" }]}
        onSelectPath={onSelectPath}
      />,
    );
    screen.getByRole("button", { name: "b.md" }).click();
    expect(onSelectPath).toHaveBeenCalledWith("a/b.md");
  });

});
