import { createContext, useContext, useEffect, useMemo, useState, type ReactNode } from "react";

export type Crumb = { label: string; to?: string };

type Ctx = { items: Crumb[] | null; set: (items: Crumb[] | null) => void };
const BreadcrumbContext = createContext<Ctx>({ items: null, set: () => undefined });

/** Lets a screen replace the shell's breadcrumb trail (`Domains / <domain> / <source> / <tab>`). */
export function BreadcrumbProvider({ children }: { children: ReactNode }) {
  const [items, set] = useState<Crumb[] | null>(null);
  const value = useMemo(() => ({ items, set }), [items]);
  return <BreadcrumbContext.Provider value={value}>{children}</BreadcrumbContext.Provider>;
}

/** The trail a screen asked for, or `null` to fall back to the nav item label. */
export function useBreadcrumbItems(): Crumb[] | null {
  return useContext(BreadcrumbContext).items;
}

export function useBreadcrumbs(items: Crumb[]): void {
  const { set } = useContext(BreadcrumbContext);
  const key = JSON.stringify(items);
  useEffect(() => {
    set(JSON.parse(key) as Crumb[]);
    return () => set(null);
  }, [key, set]);
}
