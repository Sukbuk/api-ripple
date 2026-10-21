import { TreeView, type TreeNode } from "@adsk/weave-shadcn";
import { FileText, Folder, FolderOpen } from "lucide-react";
import { memo, useMemo } from "react";

export const VAULT_TREE_PENDING_PREFIX = "__vault-tree-pending__";

export type FileTreeNode = Omit<TreeNode, "children"> & {
  path: string;
  kind?: string;
  owner?: "tool" | "user";
  openable?: boolean;
  disabled?: boolean;
  children?: FileTreeNode[];
};

export type FileTreeProps = {
  nodes: FileTreeNode[];
  selectedPath?: string | null;
  expanded?: string[];
  onExpandedChange?: (paths: string[]) => void;
  onSelectPath?: (path: string) => void;
  filter?: string;
  className?: string;
};

function isPendingNode(node: FileTreeNode): boolean {
  return node.id.startsWith(VAULT_TREE_PENDING_PREFIX) || node.path.startsWith(VAULT_TREE_PENDING_PREFIX);
}

function withPendingPlaceholders(nodes: FileTreeNode[], expanded: string[]): FileTreeNode[] {
  return nodes.map((node) => {
    const children = node.children ? withPendingPlaceholders(node.children as FileTreeNode[], expanded) : undefined;
    const isFolder = node.kind === "folder";
    const expandedHere = expanded.includes(node.id);
    let outChildren = children;
    if (isFolder && (!children || children.length === 0)) {
      outChildren = [
        {
          id: `${VAULT_TREE_PENDING_PREFIX}:${node.path}`,
          path: `${VAULT_TREE_PENDING_PREFIX}:${node.path}`,
          label: "Loading…",
          disabled: true,
          kind: "pending",
        },
      ];
    }
    const icon =
      node.kind === "folder"
        ? expandedHere
          ? <FolderOpen className="size-4" aria-hidden />
          : <Folder className="size-4" aria-hidden />
        : node.kind === "note" || node.kind === "file"
          ? <FileText className="size-4" aria-hidden />
          : node.icon;
    return { ...node, icon, children: outChildren };
  });
}

function filterNodes(nodes: FileTreeNode[], query: string): FileTreeNode[] {
  const q = query.trim().toLowerCase();
  if (!q) return nodes;
  const walk = (list: FileTreeNode[]): FileTreeNode[] =>
    list
      .map((node) => {
        if (isPendingNode(node)) return null;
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

function FileTree({
  nodes,
  selectedPath,
  expanded,
  onExpandedChange,
  onSelectPath,
  filter = "",
  className,
}: FileTreeProps) {
  const expandedList = expanded ?? [];
  const withPlaceholders = useMemo(
    () => withPendingPlaceholders(nodes, expandedList),
    [nodes, expandedList],
  );
  const visible = useMemo(() => filterNodes(withPlaceholders, filter), [withPlaceholders, filter]);
  const selected = selectedPath ?? undefined;

  return (
    <TreeView
      className={className}
      guidelines
      nodes={visible}
      selected={selected}
      expanded={expanded}
      onExpandedChange={onExpandedChange}
      onSelect={(id) => {
        if (id.startsWith(VAULT_TREE_PENDING_PREFIX)) return;
        const node = findById(visible, id);
        if (node && !isPendingNode(node)) onSelectPath?.(node.path);
      }}
    />
  );
}

export default memo(FileTree);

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
