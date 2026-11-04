import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// Dev: the API runs separately (flowbook api / uvicorn on :8000); /api is proxied to it.
const api = process.env.FLOWBOOK_API_URL ?? "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      "/api": { target: api, changeOrigin: true, rewrite: (p) => p.replace(/^\/api/, "") },
    },
  },
});
