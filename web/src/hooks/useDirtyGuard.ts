import { useEffect, useMemo, useState } from "react";

export function useDirtyGuard<T>(baseline: T, current: T, isEqual?: (a: T, b: T) => boolean) {
  const eq = isEqual ?? ((a, b) => JSON.stringify(a) === JSON.stringify(b));
  const [savedBaseline, setSavedBaseline] = useState(baseline);
  const dirty = useMemo(() => !eq(savedBaseline, current), [savedBaseline, current, eq]);

  useEffect(() => {
    setSavedBaseline(baseline);
  }, [baseline]);

  const markSaved = () => setSavedBaseline(current);

  useEffect(() => {
    const onBeforeUnload = (e: BeforeUnloadEvent) => {
      if (!dirty) return;
      e.preventDefault();
      e.returnValue = "";
    };
    window.addEventListener("beforeunload", onBeforeUnload);
    return () => window.removeEventListener("beforeunload", onBeforeUnload);
  }, [dirty]);

  return {
    dirty,
    markSaved,
    /** Align dirty baseline with server state after a successful save (avoids stale closure on refetch). */
    markBaseline: setSavedBaseline,
    resetToBaseline: () => setSavedBaseline(baseline),
  };
}
