import { GripVertical } from "lucide-react";
import {
  Children,
  Fragment,
  cloneElement,
  createContext,
  forwardRef,
  isValidElement,
  useCallback,
  useContext,
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type HTMLAttributes,
  type ReactElement,
  type ReactNode,
} from "react";
import { RESIZABLE_HANDLE_TAG, RESIZABLE_PANEL_TAG } from "./resizableMarkers";

export const RESIZABLE_PANEL_MARKER = "tas-resizable-panel-v1";

type PanelGroupDirection = "horizontal" | "vertical";

type PanelGroupContextValue = {
  direction: PanelGroupDirection;
  sizes: number[];
  setSizes: (next: number[]) => void;
  emitLayout: (next: number[]) => void;
  minSizes: number[];
  maxSizes: number[];
  dragging: boolean;
  setDragging: (v: boolean) => void;
};

const PanelGroupContext = createContext<PanelGroupContextValue | null>(null);

function flattenChildren(children: ReactNode): ReactElement[] {
  const out: ReactElement[] = [];
  for (const child of Children.toArray(children)) {
    if (!isValidElement(child)) continue;
    if (child.type === Fragment) {
      out.push(...flattenChildren((child.props as { children?: ReactNode }).children));
      continue;
    }
    out.push(child);
  }
  return out;
}

function hasTag(type: unknown, tag: symbol): boolean {
  return Boolean((type as Record<symbol, boolean> | undefined)?.[tag]);
}

function isPanelElement(el: ReactElement): boolean {
  const props = el.props as ResizablePanelProps;
  if (props.panelMarker === RESIZABLE_PANEL_MARKER) return true;
  if (hasTag(el.type, RESIZABLE_PANEL_TAG)) return true;
  // Survives duplicate module instances in split chunks (props set in app JSX).
  return (
    props.defaultSize !== undefined ||
    props.minSize !== undefined ||
    props.maxSize !== undefined
  );
}

function isHandleElement(el: ReactElement): boolean {
  if (hasTag(el.type, RESIZABLE_HANDLE_TAG)) return true;
  return (el.props as { withHandle?: boolean }).withHandle !== undefined;
}

function markComponent<T>(component: T, tag: symbol): T {
  (component as unknown as Record<symbol, boolean>)[tag] = true;
  return component;
}

/** Convert percentage weights to flex grow values (ratios preserved). */
export function flexFromPercentages(percentages: number[]): number[] {
  if (percentages.length === 0) return [];
  const sum = percentages.reduce((a, b) => a + b, 0);
  if (sum <= 0) return percentages.map(() => 1);
  return percentages.map((p) => (p / sum) * percentages.length);
}

export type ResizablePanelProps = HTMLAttributes<HTMLDivElement> & {
  defaultSize?: number;
  minSize?: number;
  maxSize?: number;
  panelMarker?: string;
  _panelIndex?: number;
};

const ResizablePanelInner = forwardRef<HTMLDivElement, ResizablePanelProps>(function ResizablePanel(
  {
    className,
    children,
    _panelIndex,
    defaultSize: _defaultSize,
    minSize: _min,
    maxSize: _max,
    panelMarker: _panelMarker = RESIZABLE_PANEL_MARKER,
    style,
    ...rest
  },
  ref,
) {
  const ctx = useContext(PanelGroupContext);
  const flex = ctx?.sizes[_panelIndex ?? 0] ?? 1;
  return (
    <div
      ref={ref}
      data-slot="resizable-panel"
      data-panel-id={_panelIndex}
      className={["min-h-0 min-w-0 overflow-hidden", className].filter(Boolean).join(" ")}
      style={{ flex: `${flex} ${flex} 0px`, ...style }}
      {...rest}
    >
      {children}
    </div>
  );
});
export const ResizablePanel = markComponent(ResizablePanelInner, RESIZABLE_PANEL_TAG);

export type ResizablePanelGroupProps = HTMLAttributes<HTMLDivElement> & {
  direction: PanelGroupDirection;
  /** Persisted percentages (0–100), one entry per visible panel in child order */
  layoutSizes?: number[];
  onLayout?: (sizes: number[]) => void;
};

export const ResizablePanelGroup = forwardRef<HTMLDivElement, ResizablePanelGroupProps>(
  function ResizablePanelGroup(
    { className, direction, layoutSizes, onLayout, children, style, ...rest },
    ref,
  ) {
    const flat = useMemo(() => flattenChildren(children), [children]);
    const panelMeta = useMemo(
      () =>
        flat
          .filter((el) => isPanelElement(el))
          .map((el) => ({
            defaultSize: (el.props as ResizablePanelProps).defaultSize ?? 1,
            minSize: (el.props as ResizablePanelProps).minSize ?? 5,
            maxSize: (el.props as ResizablePanelProps).maxSize ?? 100,
          })),
      [flat],
    );

    const panelCount = panelMeta.length;
    const layoutKey = layoutSizes?.join(",") ?? "";
    const defaultsKey = panelMeta.map((p) => `${p.defaultSize}:${p.minSize}:${p.maxSize}`).join("|");

    const initialFlex = useMemo(() => {
      if (layoutSizes && layoutSizes.length === panelCount) {
        return flexFromPercentages(layoutSizes);
      }
      return flexFromPercentages(panelMeta.map((p) => p.defaultSize));
    }, [layoutSizes, panelCount, panelMeta, defaultsKey]);

    const [sizes, setSizesState] = useState<number[]>(initialFlex);
    const [dragging, setDragging] = useState(false);

    useEffect(() => {
      if (dragging) return;
      if (layoutSizes && layoutSizes.length === panelCount) {
        setSizesState(flexFromPercentages(layoutSizes));
        return;
      }
      setSizesState(flexFromPercentages(panelMeta.map((p) => p.defaultSize)));
    }, [panelCount, defaultsKey, layoutKey, dragging, layoutSizes, panelMeta]);

    const emitLayout = useCallback(
      (next: number[]) => {
        if (!onLayout) return;
        const total = next.reduce((a, b) => a + b, 0);
        if (total <= 0) return;
        onLayout(next.map((n) => (n / total) * 100));
      },
      [onLayout],
    );

    const setSizes = useCallback((next: number[]) => {
      setSizesState(next);
    }, []);

    const ctx: PanelGroupContextValue = {
      direction,
      sizes,
      setSizes,
      emitLayout,
      minSizes: panelMeta.map((p) => p.minSize),
      maxSizes: panelMeta.map((p) => p.maxSize),
      dragging,
      setDragging,
    };

    let panelIndex = -1;
    let handleIndex = -1;
    const mapped = flat.map((child) => {
      if (isPanelElement(child)) {
        panelIndex += 1;
        return cloneElement(child, {
          _panelIndex: panelIndex,
          panelMarker: RESIZABLE_PANEL_MARKER,
          key: `panel-${panelIndex}`,
        });
      }
      if (isHandleElement(child)) {
        handleIndex += 1;
        return cloneElement(child, { key: `handle-${handleIndex}` });
      }
      return child;
    });

    return (
      <PanelGroupContext.Provider value={ctx}>
        <div
          ref={ref}
          data-slot="resizable-panel-group"
          data-panel-group-direction={direction}
          className={[
            "flex h-full w-full min-h-0 min-w-0",
            direction === "vertical" ? "flex-col" : "flex-row",
            className,
          ]
            .filter(Boolean)
            .join(" ")}
          style={style}
          {...rest}
        >
          {mapped}
        </div>
      </PanelGroupContext.Provider>
    );
  },
);

export type ResizableHandleProps = HTMLAttributes<HTMLDivElement> & {
  withHandle?: boolean;
};

const ResizableHandleInner = forwardRef<HTMLDivElement, ResizableHandleProps>(function ResizableHandle(
  { className, withHandle = true, ...rest },
  ref,
) {
  const ctx = useContext(PanelGroupContext);
  const handleRef = useRef<HTMLDivElement | null>(null);
  const dragging = useRef(false);
  const startPos = useRef(0);
  const startSizes = useRef<number[]>([]);
  const latestSizes = useRef<number[]>([]);

  const ctxRef = useRef(ctx);
  ctxRef.current = ctx;

  const setRef = useCallback(
    (node: HTMLDivElement | null) => {
      handleRef.current = node;
      if (typeof ref === "function") ref(node);
      else if (ref) ref.current = node;
    },
    [ref],
  );

  const onPointerMove = useCallback((e: PointerEvent) => {
    if (!dragging.current) return;
    const live = ctxRef.current;
    if (!live || !handleRef.current?.parentElement) return;
    const { direction, setSizes, minSizes, maxSizes } = live;
    const parent = handleRef.current.parentElement;
    const totalPx = direction === "horizontal" ? parent.offsetWidth : parent.offsetHeight;
    if (totalPx <= 0) return;

    const handles = Array.from(
      parent.querySelectorAll('[data-slot="resizable-handle"]'),
    ) as HTMLElement[];
    const left = handles.indexOf(handleRef.current);
    const right = left + 1;
    if (left < 0 || right >= startSizes.current.length) return;

    const deltaPx = (direction === "horizontal" ? e.clientX : e.clientY) - startPos.current;
    const flexTotal = startSizes.current.reduce((a, b) => a + b, 0);
    const deltaFlex = (deltaPx / totalPx) * flexTotal;

    const next = [...startSizes.current];
    const minLeft = (minSizes[left] / 100) * flexTotal;
    const minRight = (minSizes[right] / 100) * flexTotal;
    const maxLeft = (maxSizes[left] / 100) * flexTotal;
    const maxRight = (maxSizes[right] / 100) * flexTotal;

    let newLeft = next[left] + deltaFlex;
    let newRight = next[right] - deltaFlex;
    newLeft = Math.max(minLeft, Math.min(maxLeft, newLeft));
    newRight = Math.max(minRight, Math.min(maxRight, newRight));
    next[left] = newLeft;
    next[right] = newRight;
    latestSizes.current = next;
    setSizes(next);
  }, []);

  const endDrag = useCallback(() => {
    const live = ctxRef.current;
    if (dragging.current && live) {
      live.setDragging(false);
      live.emitLayout(latestSizes.current.length ? latestSizes.current : live.sizes);
    }
    dragging.current = false;
    window.removeEventListener("pointermove", onPointerMove);
    window.removeEventListener("pointerup", endDrag);
    window.removeEventListener("pointercancel", endDrag);
  }, [onPointerMove]);

  const onPointerDown = useCallback(
    (e: React.PointerEvent) => {
      const live = ctxRef.current;
      if (!live) return;
      e.preventDefault();
      e.stopPropagation();
      dragging.current = true;
      live.setDragging(true);
      startPos.current = live.direction === "horizontal" ? e.clientX : e.clientY;
      startSizes.current = [...live.sizes];
      latestSizes.current = [...live.sizes];
      const handleNode = handleRef.current;
      if (handleNode && typeof handleNode.setPointerCapture === "function") {
        handleNode.setPointerCapture(e.pointerId);
      }
      window.addEventListener("pointermove", onPointerMove);
      window.addEventListener("pointerup", endDrag);
      window.addEventListener("pointercancel", endDrag);
    },
    [endDrag, onPointerMove],
  );

  const vertical = ctx?.direction === "vertical";
  // A focusable separator needs a value (ARIA): the share of the panel group before this handle.
  const [handleIndex, setHandleIndex] = useState(0);
  useLayoutEffect(() => {
    const node = handleRef.current;
    const handles = node?.parentElement?.querySelectorAll('[data-slot="resizable-handle"]');
    if (node && handles) setHandleIndex(Array.from(handles).indexOf(node));
  });
  const sizes = ctx?.sizes ?? [];
  const total = sizes.reduce((a, b) => a + b, 0);
  const valueNow = total > 0 ? Math.round(((sizes[handleIndex] ?? 0) / total) * 100) : 50;

  return (
    <div
      ref={setRef}
      data-slot="resizable-handle"
      data-panel-group-direction={ctx?.direction}
      role="separator"
      aria-orientation={vertical ? "horizontal" : "vertical"}
      aria-label="Resize panels"
      aria-valuenow={valueNow}
      aria-valuemin={0}
      aria-valuemax={100}
      tabIndex={0}
      onPointerDown={onPointerDown}
      className={[
        "relative z-20 flex shrink-0 touch-none select-none items-center justify-center",
        "bg-[var(--divider-heavyweight)] transition-colors hover:bg-[var(--color-primary)]",
        vertical ? "h-2 w-full cursor-row-resize" : "w-2 cursor-col-resize",
        className,
      ]
        .filter(Boolean)
        .join(" ")}
      {...rest}
    >
      {withHandle ? (
        <span
          className="pointer-events-none flex size-5 items-center justify-center rounded-[var(--radius-small)] border border-[var(--border)] bg-[var(--surface-200)] text-[var(--foreground-muted)] shadow-sm"
          aria-hidden
        >
          <GripVertical className="size-3" />
        </span>
      ) : null}
    </div>
  );
});
export const ResizableHandle = markComponent(ResizableHandleInner, RESIZABLE_HANDLE_TAG);
