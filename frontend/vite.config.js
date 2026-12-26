import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const backend = process.env.VITE_BACKEND_URL || "http://127.0.0.1:8000";

// Frontend API calls use /api/* (see src/api.js). Strip that prefix before forwarding to
// FastAPI, whose routes live at the root (/auth, /sales, /events, ...). Proxying only
// /api leaves SPA routes like /sales and /events free for the browser to resolve.
const apiProxy = {
  "/api": {
    target: backend,
    changeOrigin: true,
    rewrite: (path) => path.replace(/^\/api/, ""),
  },
};

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: apiProxy,
  },
  preview: {
    port: 4173,
    proxy: apiProxy,
  },
});
