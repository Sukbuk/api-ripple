import MarkdownIt from "markdown-it";
import markdownItAnchor from "markdown-it-anchor";
import markdownItFootnote from "markdown-it-footnote";
import markdownItTaskLists from "markdown-it-task-lists";
import { headingSlug } from "./headingSlug";
import type { WikilinkResolution } from "./wikilinkPlugin";
import { wikilinkPlugin } from "./wikilinkPlugin";

export type HighlightFn = (code: string, lang: string) => string;

export function createMarkdownIt(resolutions: WikilinkResolution, highlight?: HighlightFn) {
  const md = new MarkdownIt({
    html: false,
    linkify: true,
    typographer: true,
    highlight: highlight
      ? (code, lang) => {
          const language = lang.trim().split(/\s+/)[0];
          return highlight(code, language);
        }
      : undefined,
  });

  md.use(markdownItAnchor, {
    slugify: headingSlug,
    tabIndex: false,
  });
  md.use(markdownItTaskLists, { enabled: true, label: true });
  md.use(markdownItFootnote);
  wikilinkPlugin(md, resolutions);

  const defaultImage =
    md.renderer.rules.image ??
    ((tokens, idx, options, _env, self) => self.renderToken(tokens, idx, options));

  md.renderer.rules.image = (tokens, idx, options, env, self) => {
    const token = tokens[idx];
    const srcIndex = token.attrIndex("src");
    if (srcIndex >= 0) {
      token.attrSet("loading", "lazy");
      token.attrSet("decoding", "async");
      token.attrJoin("class", "vault-md-image");
    }
    return defaultImage(tokens, idx, options, env, self);
  };

  const defaultFence =
    md.renderer.rules.fence ??
    ((tokens, idx, options, _env, self) => self.renderToken(tokens, idx, options));

  md.renderer.rules.fence = (tokens, idx, options, env, self) => {
    const token = tokens[idx];
    const info = token.info ? md.utils.unescapeAll(token.info).trim() : "";
    const lang = info.split(/\s+/g)[0] || "text";
    const inner = defaultFence(tokens, idx, options, env, self);
    return `<div class="vault-code-block" data-lang="${md.utils.escapeHtml(lang)}"><div class="vault-code-toolbar"><span class="vault-code-lang">${md.utils.escapeHtml(
      lang,
    )}</span><button type="button" class="vault-code-copy" data-copy-source="code">Copy</button></div>${inner}</div>`;
  };

  return md;
}
