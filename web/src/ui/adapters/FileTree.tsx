import { TreeView, type TreeNode } from "@adsk/weave-shadcn";
import { useMemo } from "react";

export type FileTreeNode = Omit<TreeNode, "children"> & {
  path: string;
  owner?: "tool" | "user";
  children?: FileTreeNode[];
};

export type FileTreeProps = {
  nodes: FileTreeNode[];
  selectedPath?: string | null;
  onSelectPath?: (path: string) => void;
  filter?: string;
  className?: string;
};

function filterNodes(nodes: FileTreeNode[], query: string): FileTreeNode[] {
  const q = query.trim().toLowerCase();
  if (!q) return nodes;
  const walk = (list: FileTreeNode[]): FileTreeNode[] =>
    list
      .map((node) => {
        const children = node.children ? walk(node.children as FileTreeNode[]) : undefined;
        const label = String(node.label ?? "").toLowerCase();
        const path = node.path.toLowerCase();
        const match = label.includes(q) || path.includes(q);
        if (match) return { ...node, children };
        if (children && children.length > 0) return { ...node, children };
        return null;
      })
      .filter(Boolean) as FileTreeNode[];
  return walk(nodes);
}

export default function FileTree({
  nodes,
  selectedPath,
  onSelectPath,
  filter = "",
  className,
}: FileTreeProps) {
  const visible = useMemo(() => filterNodes(nodes, filter), [nodes, filter]);
  const selected = selectedPath ?? undefined;

  return (
    <TreeView
      className={className}
      nodes={visible}
      selected={selected}
      onSelect={(id) => {
        const node = findById(visible, id);
        if (node) onSelectPath?.(node.path);
      }}
    />
  );
}

function findById(nodes: FileTreeNode[], id: string): FileTreeNode | undefined {
  for (const node of nodes) {
    if (node.id === id) return node;
    if (node.children) {
      const hit = findById(node.children as FileTreeNode[], id);
      if (hit) return hit;
    }
  }
  return undefined;
}
