import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const API = process.env.VITE_API_TARGET ?? "http://localhost:8000";
const apiPaths = ["/health", "/documents", "/search", "/query", "/extract", "/agent", "/docs", "/openapi.json"];

// Served by FastAPI under /ui in production; `npm run dev` proxies API calls to the backend.
export default defineConfig({
  base: "/ui/",
  plugins: [react(), tailwindcss()],
  server: {
    port: 5173,
    proxy: Object.fromEntries(apiPaths.map((p) => [p, { target: API, changeOrigin: true }])),
  },
  build: { outDir: "dist", sourcemap: false, chunkSizeWarningLimit: 900 },
});
