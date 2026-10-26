// @vitest-environment jsdom
import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { ResizableHandle, ResizablePanel, ResizablePanelGroup } from "@/components/layout/Resizable";

describe("Resizable panels", () => {
  it("assigns panel indices to every panel", () => {
    const { container } = render(
      <ResizablePanelGroup direction="horizontal">
        <ResizablePanel defaultSize={20}>
          <div>left</div>
        </ResizablePanel>
        <ResizableHandle />
        <ResizablePanel defaultSize={60}>
          <div>center</div>
        </ResizablePanel>
        <ResizableHandle />
        <ResizablePanel defaultSize={20}>
          <div>right</div>
        </ResizablePanel>
      </ResizablePanelGroup>,
    );
    const panels = container.querySelectorAll('[data-slot="resizable-panel"]');
    expect(panels.length).toBe(3);
    expect(panels[0].getAttribute("data-panel-id")).toBe("0");
    expect(panels[1].getAttribute("data-panel-id")).toBe("1");
    expect(panels[2].getAttribute("data-panel-id")).toBe("2");
    expect(screen.getByText("left")).toBeTruthy();
  });

  it("flattens fragment-wrapped panels (conditional side columns)", () => {
    const { container } = render(
      <ResizablePanelGroup direction="horizontal" layoutSizes={[22, 56, 22]} onLayout={() => {}}>
        <>
          <ResizablePanel defaultSize={22} minSize={14}>
            <div>filters</div>
          </ResizablePanel>
          <ResizableHandle />
        </>
        <ResizablePanel defaultSize={56} minSize={30}>
          <div>canvas</div>
        </ResizablePanel>
        <>
          <ResizableHandle />
          <ResizablePanel defaultSize={22} minSize={14}>
            <div>inspector</div>
          </ResizablePanel>
        </>
      </ResizablePanelGroup>,
    );
    const panels = container.querySelectorAll('[data-slot="resizable-panel"]');
    expect(panels.length).toBe(3);
    expect(panels[0].getAttribute("data-panel-id")).toBe("0");
    expect(panels[1].getAttribute("data-panel-id")).toBe("1");
    expect(panels[2].getAttribute("data-panel-id")).toBe("2");
  });

});
