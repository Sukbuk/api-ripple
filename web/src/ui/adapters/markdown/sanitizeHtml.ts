import DOMPurify from "dompurify";

export function sanitizeVaultHtml(html: string): string {
  const clean = DOMPurify.sanitize(html, {
    USE_PROFILES: { html: true },
    ALLOW_DATA_ATTR: true,
    ADD_ATTR: ["target", "rel", "loading", "data-wikilink", "data-vault-path", "data-lang"],
    FORBID_TAGS: ["script", "style", "iframe", "object", "embed"],
  });
  return clean.replace(/href\s*=\s*["']javascript:[^"']*["']/gi, 'href="#"');
}
