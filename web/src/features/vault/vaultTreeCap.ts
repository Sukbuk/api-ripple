import type { FileTreeNode } from "@/ui/adapters/FileTree";

export const VAULT_TREE_LOAD_MORE_PREFIX = "__vault-tree-load-more__";

export function loadMoreNodeId(folderPath: string): string {
  return `${VAULT_TREE_LOAD_MORE_PREFIX}:${folderPath}`;
}

export function isVaultTreeLoadMorePath(path: string): boolean {
  return path.startsWith(VAULT_TREE_LOAD_MORE_PREFIX);
}

export function folderPathFromLoadMore(path: string): string {
  return path.slice(VAULT_TREE_LOAD_MORE_PREFIX.length + 1);
}

export function appendLoadMoreRow(
  nodes: FileTreeNode[],
  remaining: number,
  folderPath: string,
): FileTreeNode[] {
  if (remaining <= 0) return nodes;
  return [
    ...nodes,
    {
      id: loadMoreNodeId(folderPath),
      path: loadMoreNodeId(folderPath),
      label: `Load more (${remaining} remaining)`,
      kind: "file",
    },
  ];
}

/** @deprecated Use server paging + load-more row instead. */
export const VAULT_TREE_TRUNCATED_ID = "__vault-tree-truncated__";

export function isVaultTreeSyntheticPath(path: string): boolean {
  return isVaultTreeLoadMorePath(path) || path === VAULT_TREE_TRUNCATED_ID;
}
