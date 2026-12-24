/** Prints every API call in the frontend terminal, and says why a call failed. */
import type { ProxyOptions } from "vite";

const time = () => new Date().toLocaleTimeString("en-GB");

export const logApiCalls: ProxyOptions["configure"] = (proxy) => {
  proxy.on("proxyRes", (answer, request) => {
    const status = answer.statusCode ?? 0;
    const line = `${time()} [api] ${request.method} ${request.url} ${status}`;
    if (status < 400) {
      console.log(line);
      return;
    }
    const parts: Buffer[] = [];
    answer.on("data", (part: Buffer) => parts.push(part));
    answer.on("end", () => console.error(`${line} ${Buffer.concat(parts).toString("utf8").slice(0, 500)}`));
  });
  proxy.on("error", (error, request) => {
    const reason = "code" in error && error.code === "ECONNREFUSED"
      ? "The backend is not running on port 8000. Start it in the backend folder."
      : error.message;
    console.error(`${time()} [api] ${request.method} ${request.url} failed. ${reason}`);
  });
};
