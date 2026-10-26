import type { VaultTreeNode } from "@/api/generated/models";
import type { FileTreeNode } from "@/ui/adapters/FileTree";

export function vaultNodesToFileTree(nodes: VaultTreeNode[]): FileTreeNode[] {
  return nodes.map((n) => ({
    id: n.path || n.id,
    path: n.path,
    label: n.label,
    owner: n.owner === "user" ? "user" : n.owner === "tool" ? "tool" : undefined,
    children: n.children ? vaultNodesToFileTree(n.children) : undefined,
  }));
}
