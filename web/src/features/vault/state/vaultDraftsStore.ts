import { create } from "zustand";

export type VaultDraftEntry = {
  draft: string;
  /** Server content last applied to the draft when not dirty. */
  base: string;
  baseEtag: string;
};

type VaultDraftsState = {
  byPath: Record<string, VaultDraftEntry>;
  setFromServer: (path: string, content: string, etag: string) => void;
  setDraft: (path: string, draft: string) => void;
  isDirty: (path: string) => boolean;
  getDraft: (path: string) => string | undefined;
  getEntry: (path: string) => VaultDraftEntry | undefined;
  clear: (path: string) => void;
  hasAnyDirty: () => boolean;
};

export const useVaultDraftsStore = create<VaultDraftsState>((set, get) => ({
  byPath: {},
  setFromServer: (path, content, etag) => {
    const existing = get().byPath[path];
    if (existing && existing.draft !== existing.base) {
      return;
    }
    set({
      byPath: {
        ...get().byPath,
        [path]: { draft: content, base: content, baseEtag: etag },
      },
    });
  },
  setDraft: (path, draft) => {
    const existing = get().byPath[path];
    if (!existing) {
      set({
        byPath: {
          ...get().byPath,
          [path]: { draft, base: draft, baseEtag: "" },
        },
      });
      return;
    }
    set({
      byPath: {
        ...get().byPath,
        [path]: { ...existing, draft },
      },
    });
  },
  isDirty: (path) => {
    const entry = get().byPath[path];
    if (!entry) return false;
    return entry.draft !== entry.base;
  },
  getDraft: (path) => get().byPath[path]?.draft,
  getEntry: (path) => get().byPath[path],
  clear: (path) => {
    const next = { ...get().byPath };
    delete next[path];
    set({ byPath: next });
  },
  hasAnyDirty: () =>
    Object.values(get().byPath).some((entry) => entry.draft !== entry.base),
}));
