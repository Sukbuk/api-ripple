import { Button, Stack } from "@adsk/weave-shadcn";
import { FolderPlus, FilePlus, RefreshCw, ChevronsUpDown } from "lucide-react";
import PanelHeader from "@/components/layout/PanelHeader";

type VaultExplorerHeaderProps = {
  onNewNote: () => void;
  onNewFolder: () => void;
  onRefresh: () => void;
  onCollapseAll: () => void;
};

export default function VaultExplorerHeader({
  onNewNote,
  onNewFolder,
  onRefresh,
  onCollapseAll,
}: VaultExplorerHeaderProps) {
  return (
    <PanelHeader
      title="Explorer"
      actions={
        <Stack direction="row" gap="xs">
          <Button size="sm" variant="ghost" aria-label="New note" onClick={onNewNote}>
            <FilePlus className="size-4" />
          </Button>
          <Button size="sm" variant="ghost" aria-label="New folder" onClick={onNewFolder}>
            <FolderPlus className="size-4" />
          </Button>
          <Button size="sm" variant="ghost" aria-label="Collapse all" onClick={onCollapseAll}>
            <ChevronsUpDown className="size-4" />
          </Button>
          <Button size="sm" variant="ghost" aria-label="Refresh tree" onClick={onRefresh}>
            <RefreshCw className="size-4" />
          </Button>
        </Stack>
      }
    />
  );
}
