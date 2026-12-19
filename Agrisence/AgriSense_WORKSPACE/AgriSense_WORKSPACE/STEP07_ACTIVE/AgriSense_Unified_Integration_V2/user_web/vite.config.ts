import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

/**
 * The Field Notebook is served by the same-origin BFF (CP01-D), never by a second origin.
 *
 * In development the origin allowance is explicit and loopback-only: the BFF is the only
 * thing that talks to the backend, and the browser never learns a backend address.
 */
export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    port: 5199,
    strictPort: true,
    proxy: {
      "/api": {
        target: process.env.NOTEBOOK_BFF_ORIGIN ?? "http://127.0.0.1:5198",
        changeOrigin: false,
        ws: false
      }
    }
  },
  build: { outDir: "dist", sourcemap: true, target: "es2022" },
  test: {
    environment: "jsdom",
    include: ["src/__tests__/**/*.test.{ts,tsx}"],
    globals: false,
    reporters: "default"
  }
} as never);
