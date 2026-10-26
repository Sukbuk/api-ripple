import { createMarkdownIt } from "./createMarkdownIt";
import { headingSlug } from "./headingSlug";

export type VaultHeading = {
  level: number;
  text: string;
  id: string;
};

/** Headings from markdown body (markdown-it does not emit headings inside fenced code). */
export function extractHeadings(markdown: string): VaultHeading[] {
  const md = createMarkdownIt(new Map());
  const tokens = md.parse(markdown, {});
  const out: VaultHeading[] = [];

  for (let i = 0; i < tokens.length; i += 1) {
    const token = tokens[i];
    if (token.type !== "heading_open") continue;
    const level = Number(token.tag.slice(1));
    const inline = tokens[i + 1];
    if (!inline || inline.type !== "inline") continue;
    const text = inline.content.trim();
    if (!text) continue;
    out.push({ level, text, id: headingSlug(text) });
  }

  return out;
}
