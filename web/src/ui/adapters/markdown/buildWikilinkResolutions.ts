export type VaultLinkMeta = {
  raw: string;
  path?: string | null;
};

export function buildWikilinkResolutions(links: VaultLinkMeta[] | undefined): Map<string, string | null> {
  const map = new Map<string, string | null>();
  for (const link of links ?? []) {
    map.set(link.raw, link.path ?? null);
    if (link.path) {
      map.set(link.raw.replace(/\.md$/i, ""), link.path);
    }
  }
  return map;
}
