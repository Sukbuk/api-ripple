import path from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "src"),
    },
    dedupe: ["react", "react-dom"],
  },
  build: {
    outDir: path.resolve(__dirname, "../source/apiripple/web/static"),
    emptyOutDir: true,
    rollupOptions: {
      output: {
        manualChunks(id) {
          if (id.includes("cytoscape")) return "cytoscape";
          if (id.includes("@codemirror") || id.includes("@lezer")) return "codemirror";
          if (id.includes("mermaid")) return "mermaid";
          if (id.includes("@adsk/weave-shadcn")) return "weave";
          if (id.includes("/features/graph/")) return "page-graph";
          if (id.includes("/features/cypher/")) return "page-cypher";
          if (id.includes("/features/ontology/")) return "page-ontology";
          if (id.includes("/features/vault/")) return "page-vault";
          if (
            id.includes("markdown-it") ||
            id.includes("dompurify") ||
            id.includes("highlight.js")
          ) {
            return "markdown";
          }
          if (id.includes("node_modules/react-dom") || id.includes("node_modules/react/")) {
            return "vendor-react";
          }
          if (id.includes("node_modules/react-router")) return "vendor-router";
          if (id.includes("node_modules/@tanstack")) return "vendor-query";
        },
      },
    },
  },
  server: {
    proxy: {
      "/api": "http://127.0.0.1:8765",
    },
  },
  test: {
    environment: "node",
    include: ["src/**/*.test.{ts,tsx}"],
  },
});
