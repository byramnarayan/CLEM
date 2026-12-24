import { fileURLToPath } from "node:url";
import { defineConfig } from "vitest/config";

const path = (to: string) => fileURLToPath(new URL(to, import.meta.url));

export default defineConfig({
  // "server-only" stops a build that uses server code in the browser. The tests run on the server, so it is empty here.
  resolve: { alias: { "@": path("./src"), "server-only": path("./node_modules/server-only/empty.js") } },
  test: { include: ["src/**/*.test.ts"] },
});
