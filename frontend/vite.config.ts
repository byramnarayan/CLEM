import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";
import { defineConfig } from "vite";
import { logApiCalls } from "./dev/apiLog.ts";

export default defineConfig({
  plugins: [react()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  server: {
    port: 5173,
    // If the port is busy, stop and say so. Do not move to another port without a word.
    strictPort: true,
    // Browser errors and warnings also appear in this terminal.
    forwardConsole: { unhandledErrors: true, logLevels: ["error", "warn"] },
    // API calls go to the FastAPI backend, which runs in its own terminal.
    proxy: { "/api": { target: "http://127.0.0.1:8000", configure: logApiCalls } },
  },
});
