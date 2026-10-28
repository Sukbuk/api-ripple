/**
 * Regenerates the inline first-paint theme script in index.html.
 * Keep resolve logic in sync with web/src/theme/themePrefs.ts (resolveThemeName).
 */
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const indexPath = path.join(__dirname, "..", "index.html");

const SCRIPT = `    <script>
      /* Pre-paint theme. Keep in sync with resolveThemeName in src/theme/themePrefs.ts. */
      (function () {
        try {
          // legacy-brand: the old key is read when the new one is not set yet.
          var raw =
            localStorage.getItem("apiripple-theme") || localStorage.getItem("tas-sync-theme");
          var prefs = {
            appearance: "system",
            darkColor: "gray",
            density: "medium",
            family: "adsk",
            brand: "apiripple",
          };
          if (raw && raw.charAt(0) === "{") {
            var stored = JSON.parse(raw);
            for (var k in stored) if (stored[k]) prefs[k] = stored[k];
          } else if (raw === "light-gray-medium") {
            prefs.appearance = "light";
          } else if (raw === "dark-gray-medium") {
            prefs.appearance = "dark";
          }
          var prefersDark =
            prefs.appearance === "dark" ||
            (prefs.appearance === "system" &&
              window.matchMedia("(prefers-color-scheme: dark)").matches);
          var scheme =
            prefs.family === "hig"
              ? prefersDark
                ? prefs.darkColor === "blue"
                  ? "dark-blue"
                  : "dark-gray"
                : "light-gray"
              : prefersDark
                ? "adsk-black"
                : "adsk-light";
          var root = document.documentElement;
          root.classList.add("hig-" + scheme + "-" + prefs.density);
          root.dataset.brand = prefs.brand === "hig" ? "hig" : "apiripple";
          if (prefersDark) root.classList.add("dark");
          root.style.colorScheme = prefersDark ? "dark" : "light";
        } catch (e) {
          /* ignore */
        }
      })();
    </script>`;

let html = readFileSync(indexPath, "utf8");
// The inline script is the only <script> without attributes (the app entry is type="module").
const scriptOpen = html.indexOf("<script>");
const scriptClose = html.indexOf("</script>", scriptOpen) + "</script>".length;
if (scriptOpen === -1 || scriptClose < scriptOpen) {
  console.error("theme-first-paint: could not find the inline theme script in index.html");
  process.exit(1);
}
// Replace from the start of the line so stray indentation never accumulates.
const lineStart = html.lastIndexOf("\n", scriptOpen) + 1;
html = html.slice(0, lineStart) + SCRIPT + html.slice(scriptClose);
writeFileSync(indexPath, html);
console.log("Synced index.html theme first-paint script");
