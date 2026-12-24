import type { NextConfig } from "next";

const SAFE_HEADERS = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "same-origin" },
];

const config: NextConfig = {
  poweredByHeader: false,
  devIndicators: false, // no floating button over the screens. Errors still open on the page.
  agentRules: false, // Next.js would otherwise write an AGENTS.md file here
  experimental: { agentUpgrade: false },
  // Docker needs only the files that run. See frontend/Dockerfile.
  output: process.env.BUILD_FOR_DOCKER ? "standalone" : undefined,
  headers: async () => [{ source: "/:path*", headers: SAFE_HEADERS }],
  logging: {
    // Browser warnings and errors also appear in the terminal.
    browserToTerminal: "warn",
    // src/server/gateway/log.ts already writes one line for each API call, with the reason of a failure.
    incomingRequests: { ignore: [/^\/api\//] },
  },
};

export default config;
