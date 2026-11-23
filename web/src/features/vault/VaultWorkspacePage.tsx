import { APP_NAME } from "@/brand";
import {
  Alert,
  AlertDescription,
  AlertTitle,
  Button,
  Input,
  Stack,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  Typography,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import {
  useCallback,
  useEffect,
  useMemo,
  useRef,
  useState,
  useTransition,
  useDeferredValue,
  type KeyboardEvent,
} from "react";
import { useLocation, useNavigate } from "react-router-dom";
import PageFrame from "@/components/PageFrame";
import StateBoundary from "@/components/StateBoundary";
import { useDocumentTitle } from "@/hooks/useDocumentTitle";
import {
  createVaultFile,
  createVaultFolder,
  deleteVaultFile,
  fetchVaultConflicts,
  fetchVaultFile,
  fetchVaultTree,
  putVaultFile,
  restoreVaultTrash,
} from "@/api/endpoints";
import VaultWorkspaceLayout from "./VaultWorkspaceLayout";
import "./vaultWorkspace.css";
import VaultExplorerHeader from "./explorer/VaultExplorerHeader";
import ConflictDialog from "./components/ConflictDialog";
import VaultInspectorProperty from "./components/VaultInspectorProperty";
import { PanelBody } from "@/components/layout";
import type { VaultTreeNode } from "@/api/generated/models";
import { ApiError } from "@/api/client";
import { appNotify } from "@/lib/notifyApp";
import { useShellUiStore, type VaultEditorMode } from "@/stores/shellUiStore";
import { useVaultTabsStore } from "@/stores/vaultTabsStore";
import FileTree, { type FileTreeNode } from "@/ui/adapters/FileTree";
import MarkdownEditor from "@/ui/adapters/MarkdownEditor";
import MarkdownPreview from "@/ui/adapters/MarkdownPreview";
import { findNodeByPath, isVaultFilePath, vaultHref, vaultPathFromRoute, VAULT_ROUTE_PREFIX } from "./vaultPaths";
import {
  appendLoadMoreRow,
  folderPathFromLoadMore,
  isVaultTreeLoadMorePath,
  isVaultTreeSyntheticPath,
} from "./vaultTreeCap";
import { shouldFetchFolderChildren } from "./vaultTreeLoad";
import { mergeChildrenAtPath, mergeRootListing } from "./vaultTreeMerge";
import { useVaultDraftsStore } from "./state/vaultDraftsStore";
import { usePreviewHeadingSpy } from "./hooks/usePreviewHeadingSpy";
import { extractHeadings } from "@/ui/adapters/markdown/extractHeadings";
import { splitFrontmatter } from "@/ui/adapters/markdown/splitFrontmatter";

const LAZY_TREE_DEPTH = 1;
const TREE_PAGE_SIZE = 200;

function vaultNoteHref(path: string): string {
  return vaultHref(path);
}

function mapTreeNodes(nodes: VaultTreeNode[]): FileTreeNode[] {
  return nodes.map((node) => {
    const mappedChildren = node.children?.length ? mapTreeNodes(node.children) : undefined;
    return {
      id: node.path || node.id,
      path: node.path,
      label: node.label,
      kind: node.kind,
      owner: node.owner === "user" ? "user" : node.owner === "tool" ? "tool" : undefined,
      openable: node.openable,
      children: node.kind === "folder" ? (mappedChildren ?? []) : mappedChildren,
    };
  });
}

export default function VaultWorkspacePage() {
  useDocumentTitle("Vault");
  const navigate = useNavigate();
  const location = useLocation();
  const routePath = vaultPathFromRoute(location.pathname);

  const [filter, setFilter] = useState("");
  const deferredFilter = useDeferredValue(filter);
  const mode = useShellUiStore((s) => s.vaultEditorMode);
  const setVaultEditorMode = useShellUiStore((s) => s.setVaultEditorMode);
  const [treeNodes, setTreeNodes] = useState<FileTreeNode[]>([]);
  const [expanded, setExpanded] = useState<string[]>([]);
  const [folderHints, setFolderHints] = useState<Record<string, string>>({});
  const [folderErrors, setFolderErrors] = useState<Record<string, string>>({});
  const [folderLoading, setFolderLoading] = useState<Record<string, boolean>>({});
  const [saveStatus, setSaveStatus] = useState<string>("");
  const [conflictOpen, setConflictOpen] = useState(false);
  const [conflictDisk, setConflictDisk] = useState("");
  const rootSeededRef = useRef(false);
  const loadedFolderPaths = useRef<Set<string>>(new Set());
  const inFlightLoads = useRef<Set<string>>(new Set());
  const folderPageOffsetRef = useRef<Map<string, number>>(new Map());
  const treeNodesRef = useRef(treeNodes);
  treeNodesRef.current = treeNodes;
  const [, startTreeTransition] = useTransition();

  const { tabs, activeTabId, openTab, closeTab, setActive, markDirty } = useVaultTabsStore();
  const setFromServer = useVaultDraftsStore((s) => s.setFromServer);
  const setDraftForPath = useVaultDraftsStore((s) => s.setDraft);
  const isDirty = useVaultDraftsStore((s) => s.isDirty);
  const hasAnyDirty = useVaultDraftsStore((s) => s.hasAnyDirty);
  const clearDraft = useVaultDraftsStore((s) => s.clear);

  const {
    data: treeData,
    isLoading: treeLoading,
    error: treeError,
    refetch: refetchTree,
  } = useQuery({
    queryKey: ["vault-tree"],
    queryFn: () => fetchVaultTree("", LAZY_TREE_DEPTH, 0, TREE_PAGE_SIZE),
    staleTime: Number.POSITIVE_INFINITY,
    refetchOnWindowFocus: false,
  });

  useEffect(() => {
    if (!treeData?.nodes) return;
    if (!rootSeededRef.current) {
      rootSeededRef.current = true;
      setTreeNodes(mapTreeNodes(treeData.nodes));
      return;
    }
    setTreeNodes((prev) => mergeRootListing(prev, mapTreeNodes(treeData.nodes)));
  }, [treeData]);

  const { data: conflicts } = useQuery({
    queryKey: ["vault-conflicts"],
    queryFn: fetchVaultConflicts,
  });

  const activeTab = tabs.find((t) => t.id === activeTabId) ?? null;
  const activePath = activeTab?.path ?? "";
  const filePath = activePath && isVaultFilePath(activePath, treeNodes) ? activePath : "";
  const draftEntry = useVaultDraftsStore((s) => (filePath ? s.byPath[filePath] : undefined));
  const draft = draftEntry?.draft ?? "";
  const previewRef = useRef<HTMLElement | null>(null);
  const previewBody = useMemo(() => splitFrontmatter(draft).body, [draft]);
  const outlineHeadings = useMemo(() => extractHeadings(previewBody), [previewBody]);
  const spyHeadingId = usePreviewHeadingSpy(previewRef, outlineHeadings);
  const [outlineJumpId, setOutlineJumpId] = useState<string | null>(null);

  const {
    data: fileData,
    isLoading: fileLoading,
    error: fileError,
    refetch: refetchFile,
  } = useQuery({
    queryKey: ["vault-file", filePath],
    enabled: !!filePath,
    queryFn: () => fetchVaultFile(filePath),
    staleTime: Number.POSITIVE_INFINITY,
    refetchOnWindowFocus: false,
  });

  useEffect(() => {
    if (!fileData || !filePath) return;
    setFromServer(filePath, fileData.content, fileData.etag);
    markDirty(filePath, isDirty(filePath));
  }, [fileData, filePath, markDirty, setFromServer]);

  useEffect(() => {
    if (!routePath) return;
    if (!isVaultFilePath(routePath, treeNodesRef.current) && !/\.(md|markdown)$/i.test(routePath)) {
      return;
    }
    const title = routePath.split("/").pop() ?? routePath;
    openTab({ id: routePath, path: routePath, title });
    setActive(routePath);
  }, [routePath, openTab, setActive]);

  useEffect(() => {
    if (!(fileError instanceof ApiError) || fileError.status !== 404 || !activePath) return;
    appNotify({
      variant: "error",
      title: "Note not found",
      description: activePath,
    });
    clearDraft(activePath);
    const nextPath = closeTab(activePath);
    if (nextPath) navigate(vaultNoteHref(nextPath));
    else navigate(VAULT_ROUTE_PREFIX);
  }, [activePath, clearDraft, closeTab, fileError, navigate]);

  useEffect(() => {
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      if (!hasAnyDirty()) return;
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [hasAnyDirty]);

  const diskChanged =
    !!draftEntry &&
    !!fileData &&
    draftEntry.baseEtag &&
    fileData.etag !== draftEntry.baseEtag &&
    draftEntry.draft !== draftEntry.base;

  const openNotePath = useCallback(
    (path: string) => {
      if (!path || isVaultTreeSyntheticPath(path)) return;
      const node = findNodeByPath(treeNodesRef.current, path);
      if (node?.kind === "folder") return;
      if (node?.openable === false) {
        appNotify({
          variant: "error",
          title: "Cannot open file",
          description: "This file is not a markdown note.",
        });
        return;
      }
      if (!isVaultFilePath(path, treeNodesRef.current)) return;
      const title = path.split("/").pop() ?? path;
      openTab({ id: path, path, title });
      setActive(path);
      navigate(vaultNoteHref(path));
    },
    [navigate, openTab, setActive],
  );

  const handleWikiNavigate = useCallback(
    (path: string, opts: { openInNewTab: boolean }) => {
      if (opts.openInNewTab) {
        window.open(vaultNoteHref(path), "_blank", "noopener,noreferrer");
        return;
      }
      openNotePath(path);
    },
    [openNotePath],
  );

  const activeOutlineId = outlineJumpId ?? spyHeadingId;

  const previewProps = useMemo(
    () => ({
      markdown: draft,
      frontmatter: fileData?.frontmatter,
      wikilinks: fileData?.links,
      onNavigateNote: handleWikiNavigate,
      previewRef,
      activeHeadingId: outlineJumpId,
      highlightHeadingId: activeOutlineId,
    }),
    [draft, fileData?.frontmatter, fileData?.links, handleWikiNavigate, outlineJumpId, activeOutlineId],
  );

  const loadFolderChildren = useCallback(async (folderPath: string, pageOffset = 0) => {
    if (inFlightLoads.current.has(folderPath)) return;
    const existing = findNodeByPath(treeNodesRef.current, folderPath);
    if (pageOffset === 0 && !shouldFetchFolderChildren(existing, loadedFolderPaths.current)) {
      return;
    }
    inFlightLoads.current.add(folderPath);
    setFolderErrors((prev) => {
      const next = { ...prev };
      delete next[folderPath];
      return next;
    });
    setFolderLoading((prev) => ({ ...prev, [folderPath]: true }));
    try {
      const data = await fetchVaultTree(folderPath, LAZY_TREE_DEPTH, pageOffset, TREE_PAGE_SIZE);
      const mapped = mapTreeNodes(data.nodes);
      const children =
        data.next_offset != null
          ? appendLoadMoreRow(mapped, data.total - data.next_offset, folderPath)
          : mapped;
      if (data.next_offset != null) {
        folderPageOffsetRef.current.set(folderPath, data.next_offset);
      } else {
        folderPageOffsetRef.current.delete(folderPath);
        loadedFolderPaths.current.add(folderPath);
      }
      if (data.next_offset != null && data.total > TREE_PAGE_SIZE) {
        setFolderHints((prev) => ({
          ...prev,
          [folderPath]: `${data.total} items in this folder — use Load more or Quick Open (Ctrl+P).`,
        }));
      }
      startTreeTransition(() => {
        if (pageOffset > 0) {
          setTreeNodes((prev) => {
            const node = findNodeByPath(prev, folderPath);
            const existing = (node?.children ?? []).filter((c) => !isVaultTreeLoadMorePath(c.path));
            const combined = [...existing, ...mapped];
            const finalChildren =
              data.next_offset != null
                ? appendLoadMoreRow(combined, data.total - data.next_offset, folderPath)
                : combined;
            return mergeChildrenAtPath(prev, folderPath, finalChildren);
          });
        } else {
          setTreeNodes((prev) => mergeChildrenAtPath(prev, folderPath, children));
        }
      });
    } catch (err) {
      const message = err instanceof ApiError ? err.message : "Could not load folder";
      setFolderErrors((prev) => ({ ...prev, [folderPath]: message }));
    } finally {
      inFlightLoads.current.delete(folderPath);
      setFolderLoading((prev) => ({ ...prev, [folderPath]: false }));
    }
  }, []);

  const handleTreeSelect = useCallback(
    (path: string) => {
      if (!path) return;
      if (isVaultTreeLoadMorePath(path)) {
        const folder = folderPathFromLoadMore(path);
        const offset = folderPageOffsetRef.current.get(folder);
        if (offset != null) void loadFolderChildren(folder, offset);
        return;
      }
      if (isVaultTreeSyntheticPath(path)) return;
      // Folder expand/collapse + lazy load are handled in handleExpandedChange (TreeView
      // toggles expansion before onSelect; re-expanding here prevented collapse).
      openNotePath(path);
    },
    [loadFolderChildren, openNotePath],
  );

  const handleExpandedChange = useCallback(
    (paths: string[]) => {
      const added = paths.filter((p) => !expanded.includes(p));
      setExpanded(paths);
      for (const folderPath of added) {
        const node = findNodeByPath(treeNodesRef.current, folderPath);
        if (node?.kind === "folder") void loadFolderChildren(folderPath, 0);
      }
    },
    [expanded, loadFolderChildren],
  );

  const handleCloseTab = useCallback(
    (tabId: string, tabPath: string, tabTitle: string) => {
      if (isDirty(tabPath)) {
        const ok = window.confirm(`Discard unsaved changes in "${tabTitle}"?`);
        if (!ok) return;
      }
      clearDraft(tabPath);
      const nextPath = closeTab(tabId);
      if (tabId === activeTabId) {
        if (nextPath) navigate(vaultNoteHref(nextPath));
        else navigate(VAULT_ROUTE_PREFIX);
      }
    },
    [activeTabId, clearDraft, closeTab, isDirty, navigate],
  );

  const save = async () => {
    if (!filePath || !fileData?.etag) return;
    setSaveStatus("Saving…");
    try {
      const etag = draftEntry?.baseEtag || fileData.etag;
      const res = await putVaultFile(filePath, draft, etag);
      setFromServer(filePath, draft, res.etag);
      markDirty(filePath, false);
      const time = new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
      setSaveStatus(`Saved at ${time}`);
      appNotify({ title: "Saved", description: filePath });
      void refetchFile();
    } catch (err) {
      setSaveStatus("");
      if (err instanceof ApiError && err.status === 409) {
        const body = err.detail as { current_content?: string } | undefined;
        setConflictDisk(typeof body?.current_content === "string" ? body.current_content : "");
        setConflictOpen(true);
        return;
      }
      const message = err instanceof ApiError ? err.message : "Save failed";
      appNotify({ variant: "error", title: "Could not save", description: message });
    }
  };

  useEffect(() => {
    const onKey = (e: globalThis.KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "s") {
        e.preventDefault();
        void save();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  const handleNewNote = async () => {
    const name = window.prompt("New note name", "Untitled");
    if (!name) return;
    try {
      const res = await createVaultFile(`${name}.md`, "# " + name + "\n\n");
      void refetchTree();
      openNotePath(res.path);
    } catch (err) {
      appNotify({
        variant: "error",
        title: "Could not create note",
        description: err instanceof ApiError ? err.message : "Create failed",
      });
    }
  };

  const handleNewFolder = async () => {
    const name = window.prompt("New folder name");
    if (!name) return;
    try {
      await createVaultFolder("", name);
      void refetchTree();
    } catch (err) {
      appNotify({
        variant: "error",
        title: "Could not create folder",
        description: err instanceof ApiError ? err.message : "Create failed",
      });
    }
  };

  const handleDeleteNote = async () => {
    if (!filePath || !fileData) return;
    if (!window.confirm(`Move "${filePath}" to trash?`)) return;
    try {
      const res = await deleteVaultFile(filePath, fileData.etag);
      appNotify({
        title: "Moved to trash",
        description: filePath,
        action: {
          label: "Undo",
          onClick: () => {
            void restoreVaultTrash(res.trash_key, res.original_path).then(() => {
              void refetchTree();
              openNotePath(res.original_path);
            });
          },
        },
      });
      void refetchTree();
      handleCloseTab(activeTabId!, filePath, activeTab?.title ?? filePath);
    } catch (err) {
      appNotify({
        variant: "error",
        title: "Delete failed",
        description: err instanceof ApiError ? err.message : "Delete failed",
      });
    }
  };

  const readOnlyRanges = useMemo(() => {
    const range = fileData?.generated_range;
    if (range && typeof range.start === "number" && typeof range.end === "number") {
      return [{ start: range.start, end: range.end }];
    }
    return [];
  }, [fileData?.generated_range]);

  const onTabListKeyDown = (e: KeyboardEvent<HTMLDivElement>) => {
    if (tabs.length === 0) return;
    const idx = tabs.findIndex((t) => t.id === activeTabId);
    if (e.key === "ArrowRight") {
      e.preventDefault();
      const next = tabs[(idx + 1) % tabs.length];
      setActive(next.id);
      navigate(vaultNoteHref(next.path));
    } else if (e.key === "ArrowLeft") {
      e.preventDefault();
      const next = tabs[(idx - 1 + tabs.length) % tabs.length];
      setActive(next.id);
      navigate(vaultNoteHref(next.path));
    }
  };

  const conflictPaths = new Set((conflicts?.items ?? []).map((c) => c.note_path));
  const expandedHint = Object.values(folderHints)[0];

  const fileNotEditable =
    fileError instanceof ApiError && (fileError.status === 413 || fileError.status === 415);

  return (
    <PageFrame
      fill
      title="Vault"
      description="Browse synced notes, edit user regions, and open files from changes."
      before={
        (conflicts?.items?.length ?? 0) > 0 ? (
          <Alert variant="warning">
            <AlertTitle>{conflicts!.items.length} vault conflict(s)</AlertTitle>
            <AlertDescription>
              Generated sections were edited outside {APP_NAME}. Open affected notes to compare and resolve.
            </AlertDescription>
          </Alert>
        ) : null
      }
    >
      <ConflictDialog
        open={conflictOpen}
        yours={draft}
        onDisk={conflictDisk}
        onClose={() => setConflictOpen(false)}
        onReload={() => {
          if (fileData) setFromServer(filePath, fileData.content, fileData.etag);
          setConflictOpen(false);
        }}
        onOverwrite={async () => {
          setConflictOpen(false);
          if (!filePath) return;
          try {
            const res = await putVaultFile(filePath, draft);
            setFromServer(filePath, draft, res.etag);
            markDirty(filePath, false);
          } catch (e) {
            appNotify({ variant: "error", title: "Overwrite failed", description: String(e) });
          }
        }}
      />
      <div className="flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
      <VaultWorkspaceLayout
        explorer={
          <>
          <VaultExplorerHeader
            onNewNote={() => void handleNewNote()}
            onNewFolder={() => void handleNewFolder()}
            onRefresh={() => void refetchTree()}
            onCollapseAll={() => setExpanded([])}
          />
          <PanelBody scroll className="!p-[var(--space-panel)]">
          <StateBoundary
            isLoading={treeLoading}
            error={treeError}
            onRetry={() => {
              void refetchTree();
            }}
          >
            <Stack gap="sm">
              <Input
                placeholder="Filter tree…"
                value={filter}
                onChange={(e) => setFilter(e.target.value)}
                aria-label="Filter vault tree"
              />
              {expandedHint ? (
                <Typography variant="caption" className="text-[var(--foreground-muted)]">
                  {expandedHint}
                </Typography>
              ) : null}
              {Object.entries(folderErrors).map(([folder, message]) => (
                <Stack key={folder} gap="xs" className="text-sm">
                  <Typography variant="caption" className="text-[var(--foreground-muted)]">
                    {folder}: {message}
                  </Typography>
                  <Button size="sm" variant="outline" onClick={() => void loadFolderChildren(folder, 0)}>
                    Retry
                  </Button>
                </Stack>
              ))}
              {treeNodes.length === 0 ? (
                <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">
                  No vault yet — run a sync to populate notes.
                </Typography>
              ) : (
                <FileTree
                  nodes={treeNodes}
                  filter={deferredFilter}
                  selectedPath={filePath || routePath}
                  expanded={expanded}
                  onExpandedChange={handleExpandedChange}
                  onSelectPath={handleTreeSelect}
                />
              )}
              {Object.entries(folderLoading)
                .filter(([, v]) => v)
                .map(([folder]) => (
                  <Typography key={folder} variant="caption" className="text-[var(--foreground-muted)]">
                    Loading {folder}…
                  </Typography>
                ))}
            </Stack>
          </StateBoundary>
          </PanelBody>
          </>
        }
        editor={
          <div className="vault-editor-root gap-2 p-[var(--space-panel)]">
            <div
              className="vault-editor-root__tabs flex min-w-0 flex-nowrap gap-1 overflow-x-auto pb-1 [scrollbar-width:thin]"
              role="tablist"
              aria-label="Open note tabs"
              onKeyDown={onTabListKeyDown}
            >
              {tabs.map((tab) => (
                <div key={tab.id} className="inline-flex shrink-0 items-center">
                  <Button
                    size="sm"
                    className="rounded-r-none pr-2"
                    variant={tab.id === activeTabId ? "solid" : "outline"}
                    role="tab"
                    aria-selected={tab.id === activeTabId}
                    onClick={() => {
                      setActive(tab.id);
                      navigate(vaultNoteHref(tab.path));
                    }}
                  >
                    {tab.title}
                    {tab.dirty ? " •" : ""}
                    {conflictPaths.has(tab.path) ? " ⚠" : ""}
                  </Button>
                  <Button
                    size="sm"
                    variant={tab.id === activeTabId ? "solid" : "outline"}
                    className="rounded-l-none border-l-0 px-1.5"
                    aria-label={`Close ${tab.title}`}
                    onClick={() => handleCloseTab(tab.id, tab.path, tab.title)}
                  >
                    ×
                  </Button>
                </div>
              ))}
            </div>

            <p className="sr-only" aria-live="polite">{saveStatus}</p>

            {diskChanged ? (
              <Alert variant="warning">
                <AlertTitle>Changed on disk</AlertTitle>
                <AlertDescription className="flex flex-wrap gap-2">
                  <span>This note was updated while you have unsaved edits.</span>
                  <Button
                    size="sm"
                    variant="outline"
                    onClick={() => {
                      if (fileData) setFromServer(filePath, fileData.content, fileData.etag);
                      markDirty(filePath, false);
                    }}
                  >
                    Reload
                  </Button>
                  <Button size="sm" variant="outline" onClick={() => markDirty(filePath, true)}>
                    Keep mine
                  </Button>
                </AlertDescription>
              </Alert>
            ) : null}

            {activeTab && !filePath ? (
              <Typography variant="body" className="text-[var(--foreground-muted)]">
                {findNodeByPath(treeNodes, activePath)?.kind === "folder" || activePath
                  ? `"${activePath}" is a folder — expand the tree and select a note (.md).`
                  : "Select a note from the tree to open a tab."}
              </Typography>
            ) : activeTab ? (
              <div className="vault-editor-root__body">
                <StateBoundary
                  isLoading={fileLoading}
                  error={fileError && !fileNotEditable ? fileError : null}
                  onRetry={() => void refetchFile()}
                >
                  {fileNotEditable ? (
                    <Typography variant="body" className="text-[var(--foreground-muted)]">
                      {fileError instanceof ApiError ? fileError.message : "This file cannot be opened in the editor."}
                      <span className="mt-2 block text-sm">Binary or oversized files must be opened externally.</span>
                    </Typography>
                  ) : (
                    <div className="flex min-h-0 flex-1 flex-col gap-2 overflow-hidden">
                      <div className="flex shrink-0 flex-wrap items-center justify-between gap-2">
                        <Typography variant="caption" className="min-w-0 break-all text-[var(--foreground-muted)]">
                          {activeTab.path}
                        </Typography>
                        <Stack direction="row" gap="xs" className="shrink-0">
                          <Tabs
                            value={mode}
                            onValueChange={(v) => setVaultEditorMode(v as VaultEditorMode)}
                          >
                            <TabsList>
                              <TabsTrigger value="preview">Preview</TabsTrigger>
                              <TabsTrigger value="edit">Edit</TabsTrigger>
                              <TabsTrigger value="split">Split</TabsTrigger>
                            </TabsList>
                          </Tabs>
                          <Button
                            size="sm"
                            variant="outline"
                            onClick={() => void handleDeleteNote()}
                            disabled={!filePath}
                          >
                            Delete
                          </Button>
                          <Button
                            size="sm"
                            variant="solid"
                            onClick={() => void save()}
                            disabled={!fileData?.etag || !isDirty(filePath)}
                          >
                            Save
                          </Button>
                        </Stack>
                      </div>
                      {mode === "preview" ? (
                        <div className="vault-editor-root__viewport">
                          <MarkdownPreview {...previewProps} />
                        </div>
                      ) : mode === "edit" ? (
                        <div className="vault-editor-root__viewport vault-editor-root__viewport--editor">
                          <MarkdownEditor
                            key={filePath}
                            className="min-h-0 flex-1"
                            value={draft}
                            readOnlyRanges={readOnlyRanges}
                            onChange={(v) => {
                              setDraftForPath(filePath, v);
                              markDirty(filePath, true);
                            }}
                            placeholder="Edit note…"
                          />
                        </div>
                      ) : (
                        <div className="vault-editor-root__viewport vault-editor-root__split">
                          <div className="vault-editor-root__split-pane vault-editor-root__split-pane--editor">
                            <MarkdownEditor
                              key={filePath}
                              className="min-h-0 flex-1"
                              value={draft}
                              readOnlyRanges={readOnlyRanges}
                              onChange={(v) => {
                                setDraftForPath(filePath, v);
                                markDirty(filePath, true);
                              }}
                            />
                          </div>
                          <div className="vault-editor-root__split-pane">
                            <MarkdownPreview
                              {...previewProps}
                              className="weave-prose vault-md-preview vault-md-preview--full max-w-none p-4"
                            />
                          </div>
                        </div>
                      )}
                    </div>
                  )}
                </StateBoundary>
              </div>
            ) : (
              <Typography variant="body">Select a note from the tree to open a tab.</Typography>
            )}
          </div>
        }
        inspector={
          <PanelBody scroll className="vault-inspector !p-[var(--space-panel)]">
            <Stack gap="sm" className="min-w-0 w-full">
              <Typography variant="label">Inspector</Typography>
              {activeTab && filePath ? (
                fileError && !fileNotEditable ? (
                  <Stack gap="sm" className="text-sm">
                    <Typography variant="body" className="text-[var(--foreground-muted)]">
                      Could not load this note.
                    </Typography>
                    <VaultInspectorProperty label="Path" value={filePath} mono />
                    {fileError instanceof ApiError ? (
                      <Typography variant="body" className="text-[var(--foreground-muted)]">
                        {fileError.message}
                      </Typography>
                    ) : null}
                  </Stack>
                ) : fileData ? (
                  <Tabs
                    defaultValue="properties"
                    className="flex min-w-0 w-full flex-col gap-2"
                  >
                    <TabsList className="vault-inspector__tablist" aria-label="Inspector sections">
                      <TabsTrigger value="properties">Properties</TabsTrigger>
                      <TabsTrigger value="outline">Outline</TabsTrigger>
                      <TabsTrigger value="backlinks">
                        Backlinks
                        {(fileData.backlinks_count ?? fileData.backlinks?.length ?? 0) > 0
                          ? ` (${fileData.backlinks_count ?? fileData.backlinks?.length})`
                          : ""}
                      </TabsTrigger>
                    </TabsList>
                    <TabsContent value="properties" className="mt-0 min-w-0">
                      <Stack gap="none" className="pt-1">
                        <VaultInspectorProperty label="Owner" value={fileData.owner || "—"} />
                        <VaultInspectorProperty label="Path" value={filePath} mono />
                        {fileData.page_id ? (
                          <VaultInspectorProperty label="Page id" value={fileData.page_id} mono />
                        ) : null}
                      </Stack>
                    </TabsContent>
                    <TabsContent value="outline" className="mt-0 min-w-0">
                      <Stack gap="xs" className="pt-1">
                        {outlineHeadings.length === 0 ? (
                          <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">
                            No headings in this note.
                          </Typography>
                        ) : (
                          outlineHeadings.slice(0, 48).map((heading) => (
                            <button
                              key={heading.id}
                              type="button"
                              className={`vault-inspector-outline-btn hover:text-[var(--foreground)] ${
                                activeOutlineId === heading.id
                                  ? "font-medium text-[var(--foreground)]"
                                  : "text-[var(--foreground-muted)]"
                              }`}
                              style={{ paddingLeft: `${(heading.level - 1) * 0.75}rem` }}
                              onClick={() => {
                                setOutlineJumpId(heading.id);
                                window.setTimeout(() => setOutlineJumpId(null), 800);
                              }}
                            >
                              {heading.text}
                            </button>
                          ))
                        )}
                      </Stack>
                    </TabsContent>
                    <TabsContent value="backlinks" className="mt-0 min-w-0">
                      <Stack gap="xs" className="pt-1">
                        {(fileData.backlinks ?? []).length === 0 ? (
                          <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">
                            No backlinks indexed for this note.
                          </Typography>
                        ) : (
                          (fileData.backlinks ?? []).map((src) => (
                            <button
                              key={src}
                              type="button"
                              className="vault-inspector-backlink text-[var(--link,var(--color-primary))] hover:underline"
                              onClick={() => openNotePath(src)}
                            >
                              {src}
                            </button>
                          ))
                        )}
                      </Stack>
                    </TabsContent>
                  </Tabs>
                ) : (
                  <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">
                    Loading…
                  </Typography>
                )
              ) : (
                <Typography variant="body" className="text-sm text-[var(--foreground-muted)]">
                  Open a note to see properties.
                </Typography>
              )}
            </Stack>
          </PanelBody>
        }
      />
      </div>
    </PageFrame>
  );
}
