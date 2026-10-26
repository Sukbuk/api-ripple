import { Button } from "@adsk/weave-shadcn";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { buildWikilinkResolutions, type VaultLinkMeta } from "./markdown/buildWikilinkResolutions";
import { createMarkdownIt } from "./markdown/createMarkdownIt";
import { sanitizeVaultHtml } from "./markdown/sanitizeHtml";
import { splitFrontmatter } from "./markdown/splitFrontmatter";
import "./markdown/preview.css";

export type MarkdownPreviewProps = {
  markdown: string;
  className?: string;
  frontmatter?: Record<string, unknown>;
  wikilinks?: VaultLinkMeta[];
  onNavigateNote?: (path: string, event: { openInNewTab: boolean }) => void;
  previewRef?: React.RefObject<HTMLElement | null>;
  activeHeadingId?: string | null;
  highlightHeadingId?: string | null;
};

type Hljs = {
  highlight: (code: string, options: { language: string }) => { value: string };
  highlightAuto: (code: string) => { value: string };
  getLanguage: (name: string) => unknown;
};

async function loadHljs(): Promise<Hljs> {
  const mod = await import("highlight.js");
  return mod.default as Hljs;
}

function renderProperties(frontmatter: Record<string, unknown>): React.ReactNode {
  const entries = Object.entries(frontmatter).filter(([, v]) => v !== null && v !== undefined && v !== "");
  if (entries.length === 0) return null;
  return (
    <details className="vault-frontmatter mb-4 rounded border border-[var(--border)] bg-[var(--surface-200)] p-2">
      <summary className="cursor-pointer text-sm font-medium text-[var(--foreground-muted)]">Properties</summary>
      <table className="mt-2 w-full text-sm">
        <tbody>
          {entries.map(([key, value]) => (
            <tr key={key} className="border-t border-[var(--border)] first:border-t-0">
              <th className="py-1 pr-2 text-left align-top font-medium text-[var(--foreground-muted)]">{key}</th>
              <td className="py-1 break-all">{String(value)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

export default function MarkdownPreview({
  markdown,
  className,
  frontmatter,
  wikilinks,
  onNavigateNote,
  previewRef,
  activeHeadingId,
  highlightHeadingId,
}: MarkdownPreviewProps) {
  const articleRef = useRef<HTMLElement>(null);
  const [hljsReady, setHljsReady] = useState(false);
  const [zoomSrc, setZoomSrc] = useState<string | null>(null);
  const hljsRef = useRef<Hljs | null>(null);

  const { body, frontmatter: inlineFm } = useMemo(() => splitFrontmatter(markdown), [markdown]);
  const fm = frontmatter ?? inlineFm;
  const resolutions = useMemo(() => buildWikilinkResolutions(wikilinks), [wikilinks]);

  useEffect(() => {
    let cancelled = false;
    void loadHljs().then((hljs) => {
      if (cancelled) return;
      hljsRef.current = hljs;
      setHljsReady(true);
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const html = useMemo(() => {
    const highlight =
      hljsReady && hljsRef.current
        ? (code: string, lang: string) => {
            const hljs = hljsRef.current!;
            try {
              if (lang && hljs.getLanguage(lang)) {
                return hljs.highlight(code, { language: lang }).value;
              }
              return hljs.highlightAuto(code).value;
            } catch {
              return code;
            }
          }
        : undefined;
    const md = createMarkdownIt(resolutions, highlight);
    return sanitizeVaultHtml(md.render(body));
  }, [body, resolutions, hljsReady]);

  const bindPreview = useCallback(
    (root: HTMLElement) => {
      root.querySelectorAll<HTMLButtonElement>("button.vault-code-copy").forEach((btn) => {
        btn.onclick = async () => {
          const pre = btn.closest(".vault-code-block")?.querySelector("pre");
          const text = pre?.textContent ?? "";
          try {
            await navigator.clipboard.writeText(text);
            btn.textContent = "Copied";
            window.setTimeout(() => {
              btn.textContent = "Copy";
            }, 1500);
          } catch {
            btn.textContent = "Failed";
          }
        };
      });

      root.querySelectorAll<HTMLAnchorElement>("a.vault-wikilink--resolved").forEach((anchor) => {
        const path = anchor.dataset.vaultPath;
        if (!path || !onNavigateNote) return;
        anchor.addEventListener("click", (e) => {
          e.preventDefault();
          onNavigateNote(path, { openInNewTab: e.ctrlKey || e.metaKey || e.shiftKey });
        });
        anchor.addEventListener("auxclick", (e) => {
          if (e.button === 1) {
            e.preventDefault();
            onNavigateNote(path, { openInNewTab: true });
          }
        });
      });

      root.querySelectorAll<HTMLImageElement>("img.vault-md-image").forEach((img) => {
        if (!img.style.aspectRatio && img.width && img.height) {
          img.style.aspectRatio = `${img.width} / ${img.height}`;
        }
        img.onclick = () => setZoomSrc(img.src);
      });
    },
    [onNavigateNote],
  );

  useEffect(() => {
    const root = articleRef.current;
    if (!root) return;
    bindPreview(root);
  }, [html, bindPreview]);

  useEffect(() => {
    if (!activeHeadingId) return;
    const root = articleRef.current;
    const el = root?.querySelector<HTMLElement>(`#${CSS.escape(activeHeadingId)}`);
    el?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [activeHeadingId]);

  useEffect(() => {
    const root = articleRef.current;
    if (!root) return;
    root.querySelectorAll(".vault-heading-active").forEach((el) => el.classList.remove("vault-heading-active"));
    if (highlightHeadingId) {
      root.querySelector(`#${CSS.escape(highlightHeadingId)}`)?.classList.add("vault-heading-active");
    }
  }, [highlightHeadingId, html]);

  useEffect(() => {
    if (previewRef && articleRef.current) {
      (previewRef as React.MutableRefObject<HTMLElement | null>).current = articleRef.current;
    }
  });

  return (
    <>
      <article
        ref={articleRef}
        className={className ?? "weave-prose vault-md-preview max-w-none p-4"}
        data-testid="markdown-preview"
      >
        {renderProperties(fm)}
        <div dangerouslySetInnerHTML={{ __html: html }} />
      </article>
      {zoomSrc ? (
        <div
          className="vault-image-lightbox"
          role="dialog"
          aria-modal="true"
          aria-label="Image preview"
          onClick={() => setZoomSrc(null)}
          onKeyDown={(e) => e.key === "Escape" && setZoomSrc(null)}
        >
          <Button type="button" size="sm" variant="outline" className="vault-image-lightbox__close" onClick={() => setZoomSrc(null)}>
            Close
          </Button>
          <img src={zoomSrc} alt="" className="vault-image-lightbox__img" />
        </div>
      ) : null}
    </>
  );
}
