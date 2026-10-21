/** Build percentage layout for vault explorer | editor | inspector. */
export function vaultLayoutPercentages(
  explorerOpen: boolean,
  inspectorOpen: boolean,
  explorerSize: number,
  inspectorSize: number,
): number[] {
  const e = Math.max(14, Math.min(40, explorerSize));
  const i = Math.max(14, Math.min(40, inspectorSize));
  if (explorerOpen && inspectorOpen) {
    const mid = Math.max(30, 100 - e - i);
    return [e, mid, i];
  }
  if (explorerOpen) return [e, 100 - e];
  if (inspectorOpen) return [100 - i, i];
  return [100];
}

/** Apply vault onLayout percentages back to stored explorer/inspector sizes. */
export function vaultLayoutFromPercentages(
  sizes: number[],
  explorerOpen: boolean,
  inspectorOpen: boolean,
): { explorerSize?: number; inspectorSize?: number } {
  if (explorerOpen && inspectorOpen && sizes.length >= 3) {
    return { explorerSize: sizes[0], inspectorSize: sizes[2] };
  }
  if (explorerOpen && !inspectorOpen && sizes.length >= 2) {
    return { explorerSize: sizes[0] };
  }
  if (!explorerOpen && inspectorOpen && sizes.length >= 2) {
    return { inspectorSize: sizes[1] };
  }
  return {};
}
