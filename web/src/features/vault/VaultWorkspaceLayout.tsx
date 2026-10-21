import {
  ResizableHandle,
  ResizablePanel,
  ResizablePanelGroup,
  Sheet,
  SheetContent,
} from "@adsk/weave-shadcn";
import type { ReactNode } from "react";
import { useShellUiStore } from "@/stores/shellUiStore";
import { useMediaQuery } from "@/hooks/useMediaQuery";
import { Panel } from "@/components/layout";

type VaultWorkspaceLayoutProps = {
  explorer: ReactNode;
  editor: ReactNode;
  inspector: ReactNode;
};

export default function VaultWorkspaceLayout({
  explorer,
  editor,
  inspector,
}: VaultWorkspaceLayoutProps) {
  const narrow = useMediaQuery("(max-width: 1023px)");
  const { vaultLayout, setVaultLayout } = useShellUiStore();

  if (narrow) {
    return (
      <Panel grow className="flex min-h-0 flex-1 flex-col overflow-hidden">
        <div className="min-h-0 flex-1 overflow-hidden">{editor}</div>
        <Sheet open={vaultLayout.explorerOpen} onOpenChange={(open) => setVaultLayout({ explorerOpen: open })}>
          <SheetContent side="left" className="w-[min(20rem,90vw)] p-0">
            {explorer}
          </SheetContent>
        </Sheet>
        <Sheet open={vaultLayout.inspectorOpen} onOpenChange={(open) => setVaultLayout({ inspectorOpen: open })}>
          <SheetContent side="right" className="w-[min(22rem,90vw)] p-0">
            {inspector}
          </SheetContent>
        </Sheet>
      </Panel>
    );
  }

  return (
    <Panel grow className="min-h-0 flex-1 overflow-hidden">
      <ResizablePanelGroup
        direction="horizontal"
        className="min-h-0 flex-1"
        onLayout={(sizes) => {
          if (sizes.length >= 3) {
            setVaultLayout({ explorerSize: sizes[0], inspectorSize: sizes[2] });
          }
        }}
      >
        {vaultLayout.explorerOpen ? (
          <>
            <ResizablePanel defaultSize={vaultLayout.explorerSize} minSize={14} maxSize={40}>
              <div className="flex h-full min-h-0 flex-col border-r border-border">{explorer}</div>
            </ResizablePanel>
            <ResizableHandle />
          </>
        ) : null}
        <ResizablePanel minSize={30}>{editor}</ResizablePanel>
        {vaultLayout.inspectorOpen ? (
          <>
            <ResizableHandle />
            <ResizablePanel defaultSize={vaultLayout.inspectorSize} minSize={14} maxSize={40}>
              <div className="flex h-full min-h-0 flex-col border-l border-border">{inspector}</div>
            </ResizablePanel>
          </>
        ) : null}
      </ResizablePanelGroup>
    </Panel>
  );
}
