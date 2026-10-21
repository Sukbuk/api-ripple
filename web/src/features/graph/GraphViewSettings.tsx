import {
  Button,
  IconButton,
  Label,
  Popover,
  PopoverContent,
  PopoverTrigger,
  Select,
  SelectContent,
  SelectItem,
  SelectTrigger,
  SelectValue,
  Slider,
  Stack,
  Switch,
  ToggleGroup,
  ToggleGroupItem,
  Typography,
} from "@adsk/weave-shadcn";
import { Settings2 } from "lucide-react";
import type { RefObject } from "react";
import type { GraphCanvasHandle } from "@/ui/adapters/GraphCanvas";
import {
  type GraphLabelMode,
  type GraphLayoutName,
  useGraphViewStore,
} from "@/stores/graphViewStore";

type GraphViewSettingsProps = {
  canvasRef: RefObject<GraphCanvasHandle | null>;
};

export default function GraphViewSettings({ canvasRef }: GraphViewSettingsProps) {
  const {
    layout,
    spacing,
    labelMode,
    labelSize,
    edgeLabels,
    zoomSpeed,
    setGraphView,
    reset,
  } = useGraphViewStore();

  return (
    <Popover>
      <PopoverTrigger asChild>
        <IconButton variant="outline" size="sm" aria-label="View settings">
          <Settings2 className="size-4" />
        </IconButton>
      </PopoverTrigger>
      <PopoverContent className="w-80" align="end">
        <Stack gap="md">
          <Typography variant="title">View settings</Typography>

          <Stack gap="xs">
            <Label>Layout</Label>
            <Stack direction="row" gap="sm" className="items-center">
              <Select
                value={layout}
                onValueChange={(v) => setGraphView({ layout: v as GraphLayoutName })}
              >
                <SelectTrigger className="h-8 flex-1">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="fcose">Force (fcose)</SelectItem>
                  <SelectItem value="cose">CoSE</SelectItem>
                  <SelectItem value="concentric">Concentric</SelectItem>
                  <SelectItem value="breadthfirst">Breadth-first</SelectItem>
                  <SelectItem value="grid">Grid</SelectItem>
                </SelectContent>
              </Select>
              <Button
                size="sm"
                variant="outline"
                onClick={() => canvasRef.current?.runLayout(layout)}
              >
                Re-run
              </Button>
            </Stack>
          </Stack>

          <Stack gap="xs">
            <Label>Spacing ({spacing.toFixed(1)}×)</Label>
            <Slider
              min={0.5}
              max={2}
              step={0.1}
              value={[spacing]}
              onValueChange={([v]) => setGraphView({ spacing: v })}
            />
          </Stack>

          <Stack gap="xs">
            <Label>Label size ({labelSize}px)</Label>
            <Slider
              min={8}
              max={16}
              step={1}
              value={[labelSize]}
              onValueChange={([v]) => setGraphView({ labelSize: v })}
            />
          </Stack>

          <Stack gap="xs">
            <Label>Zoom speed ({zoomSpeed.toFixed(1)}×)</Label>
            <Slider
              min={0.25}
              max={3}
              step={0.25}
              value={[zoomSpeed]}
              onValueChange={([v]) => setGraphView({ zoomSpeed: v })}
            />
          </Stack>

          <Stack gap="xs">
            <Label>Labels</Label>
            <ToggleGroup
              type="single"
              value={labelMode}
              onValueChange={(v) => {
                if (v) setGraphView({ labelMode: v as GraphLabelMode });
              }}
              className="justify-start"
            >
              <ToggleGroupItem value="auto" size="sm">Auto</ToggleGroupItem>
              <ToggleGroupItem value="always" size="sm">Always</ToggleGroupItem>
              <ToggleGroupItem value="selected" size="sm">Selection</ToggleGroupItem>
            </ToggleGroup>
          </Stack>

          <Stack direction="row" gap="sm" className="items-center justify-between">
            <Label htmlFor="edge-labels">Edge labels</Label>
            <Switch
              id="edge-labels"
              checked={edgeLabels}
              onCheckedChange={(checked) => setGraphView({ edgeLabels: checked })}
            />
          </Stack>

          <Button variant="ghost" size="sm" onClick={() => reset()}>
            Reset to defaults
          </Button>
        </Stack>
      </PopoverContent>
    </Popover>
  );
}
