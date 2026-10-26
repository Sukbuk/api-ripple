import type { MarkdownIt } from "markdown-it";

export type WikilinkResolution = Map<string, string | null>;

export function wikilinkPlugin(md: MarkdownIt, resolutions: WikilinkResolution): void {
  md.inline.ruler.before("link", "wikilink", (state, silent) => {
    const start = state.pos;
    if (state.src.charCodeAt(start) !== 0x5b /* [ */) return false;
    if (state.src.charCodeAt(start + 1) !== 0x5b) return false;

    let pos = start + 2;
    const max = state.posMax;
    while (pos < max) {
      if (state.src.charCodeAt(pos) === 0x5d /* ] */ && state.src.charCodeAt(pos + 1) === 0x5d) {
        break;
      }
      pos += 1;
    }
    if (pos >= max - 1) return false;

    const label = state.src.slice(start + 2, pos).trim();
    if (!label) return false;

    if (!silent) {
      const resolved = resolutions.get(label) ?? resolutions.get(label.replace(/\.md$/i, "")) ?? null;
      const token = state.push("wikilink", "a", 0);
      token.content = label;
      token.meta = { resolved };
    }

    state.pos = pos + 2;
    return true;
  });

  md.renderer.rules.wikilink = (tokens, idx) => {
    const token = tokens[idx];
    const label = String(token.content);
    const resolved = (token.meta as { resolved?: string | null })?.resolved ?? null;
    const safeLabel = md.utils.escapeHtml(label);
    if (resolved) {
      return `<a href="#" class="vault-wikilink vault-wikilink--resolved" data-vault-path="${md.utils.escapeHtml(
        resolved,
      )}" data-wikilink="${safeLabel}">${safeLabel}</a>`;
    }
    return `<a href="#" class="vault-wikilink vault-wikilink--broken" data-wikilink="${safeLabel}" aria-disabled="true">${safeLabel}</a>`;
  };
}
