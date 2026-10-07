import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

export default defineConfig({
  plugins: [react()],
  base: "/",
  build: {
    outDir: "../source/tas_sync/web/static",
    emptyOutDir: true,
  },
});
