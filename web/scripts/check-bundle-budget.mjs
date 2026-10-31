import { readdirSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { gzipSync } from "node:zlib";

const distCandidates = [
  join(process.cwd(), "..", "source", "apiripple", "web", "static", "assets"),
  join(process.cwd(), "dist", "assets"),
];
const dist = distCandidates.find((p) => {
  try {
    return readdirSync(p).length > 0;
  } catch {
    return false;
  }
});
if (!dist) {
  console.error("No build assets found — run npm run build first");
  process.exit(1);
}
const ENTRY_MAX_KB = 150;
const ROUTE_MAX_KB = 400;

function gzipSizeKb(path) {
  const buf = readFileSync(path);
  return gzipSync(buf).length / 1024;
}

const files = readdirSync(dist).filter((f) => f.endsWith(".js"));
let failed = false;
for (const file of files) {
  const kb = gzipSizeKb(join(dist, file));
  const isEntry = file.startsWith("index-");
  const isVendor =
    file.startsWith("weave-") ||
    file.startsWith("codemirror-") ||
    file.startsWith("cytoscape-") ||
    file.startsWith("markdown-") ||
    file.startsWith("vendor-");
  const limit = isEntry ? ENTRY_MAX_KB : isVendor ? 9999 : ROUTE_MAX_KB;
  if (kb > limit) {
    console.error(`Budget exceeded: ${file} ${kb.toFixed(1)} KB gzip (limit ${limit} KB)`);
    failed = true;
  }
}
if (failed) {
  process.exit(1);
}
console.log(`Bundle budget OK (${files.length} chunks checked)`);
