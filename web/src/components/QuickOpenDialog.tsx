import {
  CommandDialog,
  CommandEmpty,
  CommandGroup,
  CommandInput,
  CommandItem,
  CommandList,
} from "@adsk/weave-shadcn";
import { useQuery } from "@tanstack/react-query";
import type { ReactNode } from "react";
import { useEffect, useMemo, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/api/client";
import { useVaultTabsStore } from "@/stores/vaultTabsStore";

type CommandPaletteDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title?: string;
  description?: string;
  children?: ReactNode;
  shouldFilter?: boolean;
};
const CommandPaletteDialog = CommandDialog as (props: CommandPaletteDialogProps) => JSX.Element;

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

function useDebouncedValue<T>(value: T, delayMs: number): T {
  const [debounced, setDebounced] = useState(value);
  useEffect(() => {
    const id = window.setTimeout(() => setDebounced(value), delayMs);
    return () => window.clearTimeout(id);
  }, [value, delayMs]);
  return debounced;
}

export default function QuickOpenDialog({ open, onOpenChange }: Props) {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const debouncedQuery = useDebouncedValue(query, 150);
  const tabs = useVaultTabsStore((s) => s.tabs);

  const recents = useMemo(
    () =>
      [...tabs]
        .reverse()
        .slice(0, 8)
        .map((t) => ({ note_path: t.path, title: t.title })),
    [tabs],
  );

  const trimmed = debouncedQuery.trim();
  const { data: hits, isFetching } = useQuery({
    queryKey: ["quick-open", trimmed],
    enabled: open && trimmed.length >= 1,
    queryFn: async () => {
      const res = await api<{ items: { note_path: string; title: string }[] }>(
        `/api/vault/search?q=${encodeURIComponent(trimmed)}&limit=20`,
      );
      return res.items ?? [];
    },
    staleTime: 10_000,
  });

  const openNote = (notePath: string) => {
    navigate(`/library/${notePath.split("/").map(encodeURIComponent).join("/")}`);
    onOpenChange(false);
    setQuery("");
  };

  const showRecents = open && trimmed.length === 0 && recents.length > 0;
  const showSearch = trimmed.length >= 1;

  return (
    <CommandPaletteDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Quick open"
      description="Open a vault note by title or path"
      shouldFilter={false}
    >
      <CommandInput
        placeholder="Search notes and pages…"
        value={query}
        onValueChange={setQuery}
      />
      <CommandList>
        {showSearch && isFetching ? (
          <CommandEmpty>Searching…</CommandEmpty>
        ) : showSearch && (hits ?? []).length === 0 ? (
          <CommandEmpty>No matches</CommandEmpty>
        ) : showSearch ? null : (
          <CommandEmpty>Type to search the vault index.</CommandEmpty>
        )}
        {showRecents ? (
          <CommandGroup heading="Recent">
            {recents.map((hit) => (
              <CommandItem key={`recent-${hit.note_path}`} onSelect={() => openNote(hit.note_path)}>
                <span className="truncate">{hit.title}</span>
                <span className="ml-2 truncate text-xs text-[var(--foreground-muted)]">{hit.note_path}</span>
              </CommandItem>
            ))}
          </CommandGroup>
        ) : null}
        {showSearch && (hits ?? []).length > 0 ? (
          <CommandGroup heading="Vault notes">
            {(hits ?? []).map((hit) => (
              <CommandItem key={hit.note_path} onSelect={() => openNote(hit.note_path)}>
                <span className="truncate">{hit.title}</span>
                <span className="ml-2 truncate text-xs text-[var(--foreground-muted)]">{hit.note_path}</span>
              </CommandItem>
            ))}
          </CommandGroup>
        ) : null}
      </CommandList>
    </CommandPaletteDialog>
  );
}
