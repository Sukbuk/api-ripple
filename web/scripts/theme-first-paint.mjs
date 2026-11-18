/**
 * Regenerates public/theme-prepaint.js for CSP-safe first paint.
 * Keep resolve logic in sync with web/src/theme/themePrefs.ts (resolveThemeName).
 */
import { readFileSync, writeFileSync } from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const outPath = path.join(__dirname, "..", "public", "theme-prepaint.js");

const SCRIPT = `/* Pre-paint theme (no inline script — works with CSP script-src 'self'). Keep in sync with themePrefs.ts */
(function () {
  try {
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
      for (var k in stored) {
        if (stored[k]) prefs[k] = stored[k];
      }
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
    root.dataset.density = prefs.density;
    if (prefersDark) root.classList.add("dark");
    root.style.colorScheme = prefersDark ? "dark" : "light";
  } catch (e) {
    /* ignore */
  }
})();
`;

let existing = "";
try {
  existing = readFileSync(outPath, "utf8");
} catch {
  /* first run */
}
if (existing !== SCRIPT) {
  writeFileSync(outPath, SCRIPT, "utf8");
}
console.log("Synced public/theme-prepaint.js");