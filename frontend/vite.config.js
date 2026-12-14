import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const API = process.env.VITE_PROXY_API || "http://localhost:8000";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": API, "/health": API } },
});
