import { useEffect, useState, type RefObject } from "react";
import type { VaultHeading } from "@/ui/adapters/markdown/extractHeadings";

export function usePreviewHeadingSpy(
  previewRef: RefObject<HTMLElement | null>,
  headings: VaultHeading[],
): string | null {
  const [activeId, setActiveId] = useState<string | null>(null);

  useEffect(() => {
    const root = previewRef.current;
    if (!root || headings.length === 0) {
      setActiveId(null);
      return;
    }

    const elements = headings
      .map((h) => root.querySelector<HTMLElement>(`#${CSS.escape(h.id)}`))
      .filter(Boolean) as HTMLElement[];

    if (elements.length === 0) return;

    const observer = new IntersectionObserver(
      (entries) => {
        const visible = entries
          .filter((e) => e.isIntersecting)
          .sort((a, b) => a.boundingClientRect.top - b.boundingClientRect.top);
        if (visible[0]?.target.id) {
          setActiveId(visible[0].target.id);
        }
      },
      { root, rootMargin: "-20% 0px -70% 0px", threshold: 0 },
    );

    for (const el of elements) observer.observe(el);
    return () => observer.disconnect();
  }, [headings, previewRef]);

  return activeId;
}
