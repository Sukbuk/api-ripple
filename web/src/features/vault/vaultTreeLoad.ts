import type { FileTreeNode } from "@/ui/adapters/FileTree";
import { isVaultTreeLoadMorePath } from "./vaultTreeCap";

/**
 * Whether to call GET /api/vault/tree?path= for this folder.
 * `loaded` is mutated when a folder is considered fully listed at the current depth.
 */
export function shouldFetchFolderChildren(
  node: FileTreeNode | undefined,
  loaded: Set<string>,
): boolean {
  if (!node || node.kind !== "folder") return false;
  if (loaded.has(node.path)) return false;
  if (node.children?.some((c) => isVaultTreeLoadMorePath(c.path))) return false;
  if (!node.children || node.children.length === 0) return true;
  if (node.children.some((c) => c.kind === "note" || c.kind === "file")) {
    loaded.add(node.path);
    return false;
  }
  // e.g. APS → 26 API folders from the root tree response
  if (node.children.length > 1) {
    loaded.add(node.path);
    return false;
  }
  // Single depth-capped folder placeholder (e.g. API Reference → HTTP Specification)
  return true;
}
