import type { FileTreeNode } from "@/ui/adapters/FileTree";
import { isVaultTreeLoadMorePath } from "./vaultTreeCap";

/** Replace root-level listing while preserving expanded folder subtrees. */
export function mergeRootListing(prev: FileTreeNode[], fresh: FileTreeNode[]): FileTreeNode[] {
  const prior = new Map(prev.map((n) => [n.path, n]));
  return fresh.map((node) => {
    const old = prior.get(node.path);
    if (node.kind === "folder" && old?.children?.length) {
      return { ...node, children: old.children };
    }
    return node;
  });
}

/** Append paged children (excluding prior load-more row) under a folder. */
export function appendChildrenAtPath(
  nodes: FileTreeNode[],
  parentPath: string,
  extra: FileTreeNode[],
): FileTreeNode[] {
  return nodes.map((node) => {
    if (node.path === parentPath) {
      const existing = (node.children ?? []).filter((c) => !isVaultTreeLoadMorePath(c.path));
      const merged = [...existing, ...extra];
      return { ...node, children: merged };
    }
    if (node.children?.length) {
      return { ...node, children: appendChildrenAtPath(node.children, parentPath, extra) };
    }
    return node;
  });
}

/** Attach fetched folder children into the in-memory vault tree. */
export function mergeChildrenAtPath(
  nodes: FileTreeNode[],
  parentPath: string,
  children: FileTreeNode[],
): FileTreeNode[] {
  return nodes.map((node) => {
    if (node.path === parentPath) {
      const prior = new Map((node.children ?? []).map((c) => [c.path, c]));
      const merged = children.map((child) => {
        const old = prior.get(child.path);
        if (child.kind === "folder" && old?.children?.length) {
          return { ...child, children: old.children };
        }
        return child;
      });
      return { ...node, children: merged };
    }
    if (node.children?.length) {
      return { ...node, children: mergeChildrenAtPath(node.children, parentPath, children) };
    }
    return node;
  });
}
