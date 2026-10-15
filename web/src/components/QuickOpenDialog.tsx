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
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "@/api/client";

type CommandPaletteDialogProps = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title?: string;
  description?: string;
  children?: ReactNode;
};
const CommandPaletteDialog = CommandDialog as (props: CommandPaletteDialogProps) => JSX.Element;

type Props = {
  open: boolean;
  onOpenChange: (open: boolean) => void;
};

export default function QuickOpenDialog({ open, onOpenChange }: Props) {
  const navigate = useNavigate();
  const [query, setQuery] = useState("");

  const { data: hits } = useQuery({
    queryKey: ["quick-open", query],
    enabled: open && query.trim().length >= 1,
    queryFn: async () => {
      const res = await api<{ items: { note_path: string; title: string }[] }>(
        `/api/vault/search?q=${encodeURIComponent(query.trim())}&limit=20`,
      );
      return res.items ?? [];
    },
    staleTime: 10_000,
  });

  const openNote = (notePath: string) => {
    navigate(`/vault/${notePath.split("/").map(encodeURIComponent).join("/")}`);
    onOpenChange(false);
    setQuery("");
  };

  return (
    <CommandPaletteDialog
      open={open}
      onOpenChange={onOpenChange}
      title="Quick open"
      description="Open a vault note by title or path"
    >
      <CommandInput
        placeholder="Search notes and pages…"
        value={query}
        onValueChange={setQuery}
      />
      <CommandList>
        <CommandEmpty>Type to search the vault index.</CommandEmpty>
        <CommandGroup heading="Vault notes">
          {(hits ?? []).map((hit) => (
            <CommandItem key={hit.note_path} onSelect={() => openNote(hit.note_path)}>
              <span className="truncate">{hit.title}</span>
              <span className="ml-2 truncate text-xs text-[var(--foreground-muted)]">{hit.note_path}</span>
            </CommandItem>
          ))}
        </CommandGroup>
      </CommandList>
    </CommandPaletteDialog>
  );
}
