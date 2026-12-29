import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The build goes to ../web/ui, where web_app.py serves it. While developing, the API comes from web_app.py on port 5000.
const python = "http://127.0.0.1:5000";
export default defineConfig(({ command }) => ({
  plugins: [react()],
  base: command === "build" ? "/web/ui/" : "/",
  build: { outDir: "../web/ui", emptyOutDir: true, chunkSizeWarningLimit: 900 },
  server: { port: 5173, strictPort: true, proxy: { "/api": python, "/web": python } },
}));
