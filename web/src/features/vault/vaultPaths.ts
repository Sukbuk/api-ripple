import type { FileTreeNode } from "@/ui/adapters/FileTree";

export const VAULT_ROUTE_PREFIX = "/library";

export function vaultHref(path: string): string {
  if (!path) return VAULT_ROUTE_PREFIX;
  return `${VAULT_ROUTE_PREFIX}/${path.split("/").map(encodeURIComponent).join("/")}`;
}

export function vaultPathFromRoute(pathname: string): string {
  const prefix = pathname.startsWith(VAULT_ROUTE_PREFIX)
    ? VAULT_ROUTE_PREFIX
    : pathname.startsWith("/vault")
      ? "/vault"
      : "";
  if (!prefix) return "";
  const rest = pathname.slice(prefix.length).replace(/^\//, "");
  if (!rest) return "";
  try {
    return rest.split("/").map((segment) => decodeURIComponent(segment)).join("/");
  } catch {
    return rest;
  }
}

export function findNodeByPath(nodes: FileTreeNode[], path: string): FileTreeNode | undefined {
  for (const node of nodes) {
    if (node.path === path) return node;
    if (node.children?.length) {
      const hit = findNodeByPath(node.children, path);
      if (hit) return hit;
    }
  }
  return undefined;
}

/** True when the path should be loaded via GET /api/vault/file (not a folder). */
export function isVaultFilePath(path: string, nodes: FileTreeNode[]): boolean {
  const node = findNodeByPath(nodes, path);
  if (node) {
    if (node.kind === "folder") return false;
    if (node.openable === false) return false;
    return true;
  }
  return /\.(md|markdown)$/i.test(path);
}
