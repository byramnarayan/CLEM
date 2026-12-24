import "server-only";

/** Where FastAPI runs. Only the Next.js server knows this address. The browser never does. */
export const backendUrl = () => process.env.BACKEND_URL ?? "http://127.0.0.1:8000";

/** The longest wait for one answer. The live line stays open, so it has no limit. */
export const LONGEST_WAIT_MS = 120_000;
export const LIVE_PATH = "/api/live";
