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
      (function () {
        try {
          var raw = localStorage.getItem("tas-sync-theme");
          if (!raw) return;
          var prefs = { appearance: "system", darkColor: "gray", density: "medium" };
          if (raw.charAt(0) === "{") {
            prefs = JSON.parse(raw);
          } else if (raw === "system") {
            prefs.appearance = "system";
          } else if (raw === "light-gray-medium") {
            prefs.appearance = "light";
          } else if (raw === "dark-gray-medium") {
            prefs.appearance = "dark";
          }
          var density = prefs.density || "medium";
          var darkColor = prefs.darkColor || "gray";
          var appearance = prefs.appearance || "system";
          var prefersDark =
            appearance === "dark" ||
            (appearance === "system" &&
              window.matchMedia("(prefers-color-scheme: dark)").matches);
          var themeName = prefersDark
            ? (darkColor === "blue" ? "dark-blue-" : "dark-gray-") + density
            : "light-gray-" + density;
          var root = document.documentElement;
          root.classList.add("hig-" + themeName);
          if (prefersDark) root.classList.add("dark");
        } catch (e) {
          /* ignore */
        }
      })();
    </script>`;

let html = readFileSync(indexPath, "utf8");
const marker = 'localStorage.getItem("tas-sync-theme")';
const start = html.indexOf(marker);
if (start === -1) {
  console.error("theme-first-paint: could not find theme script in index.html");
  process.exit(1);
}
const scriptOpen = html.lastIndexOf("<script>", start);
const scriptClose = html.indexOf("</script>", start) + "</script>".length;
html = html.slice(0, scriptOpen) + SCRIPT + html.slice(scriptClose);
writeFileSync(indexPath, html);
console.log("Synced index.html theme first-paint script");
