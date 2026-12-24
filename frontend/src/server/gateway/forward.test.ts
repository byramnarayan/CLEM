import { createServer, type IncomingMessage, type Server, type ServerResponse } from "node:http";
import type { AddressInfo } from "node:net";
import { afterAll, beforeAll, beforeEach, describe, expect, it, vi } from "vitest";
import { forward } from "./forward";

/** A pretend FastAPI. Each test says how it answers. */
let answer: (request: IncomingMessage, response: ServerResponse) => void;
let backend: Server;
const printed: string[] = [];

beforeAll(async () => {
  backend = createServer((request, response) => answer(request, response));
  await new Promise<void>((ready) => backend.listen(0, "127.0.0.1", ready));
  vi.stubEnv("BACKEND_URL", `http://127.0.0.1:${(backend.address() as AddressInfo).port}`);
  for (const level of ["log", "warn", "error"] as const) vi.spyOn(console, level).mockImplementation((line) => { printed.push(line); });
});
afterAll(() => { backend.closeAllConnections(); backend.close(); vi.unstubAllEnvs(); });
beforeEach(() => { printed.length = 0; });

const call = (path: string, init?: RequestInit) =>
  forward(new Request(`http://localhost:3000${path}`, { ...init, headers: { host: "localhost:3000", ...init?.headers } }));

describe("the gateway", () => {
  it("passes the address, the body and the sign-in cookie, and nothing private", async () => {
    let seen: { url?: string; body: string; headers: IncomingMessage["headers"] } | undefined;
    answer = (request, response) => {
      let body = "";
      request.on("data", (part) => { body += part; });
      request.on("end", () => {
        seen = { url: request.url, body, headers: request.headers };
        response.setHeader("set-cookie", ["a=1; HttpOnly", "b=2"]).setHeader("x-inside", "secret").end('{"ok":true}');
      });
    };
    const result = await call("/api/cases/1/what-if?version=2", {
      method: "POST", body: '{"n":1}', headers: { cookie: "clem=abc", "content-type": "application/json", "x-other": "1", origin: "http://localhost:3000" },
    });
    expect(seen).toMatchObject({ url: "/api/cases/1/what-if?version=2", body: '{"n":1}', headers: { cookie: "clem=abc" } });
    expect(seen?.headers["x-other"]).toBeUndefined();
    expect(await result.json()).toEqual({ ok: true });
    expect(result.headers.getSetCookie()).toEqual(["a=1; HttpOnly", "b=2"]);
    expect(result.headers.get("x-inside")).toBeNull();
  });

  it("keeps the backend's refusal and prints the reason", async () => {
    answer = (_, response) => response.writeHead(400).end('{"message":"The amount is wrong.","code":"bad_amount"}');
    const result = await call("/api/cases");
    expect(result.status).toBe(400);
    expect(await result.json()).toEqual({ message: "The amount is wrong.", code: "bad_amount" });
    expect(printed[0]).toMatch(/GET \/api\/cases 400 in \d+ ms\. The amount is wrong\./);
  });

  it("refuses a change that comes from another website", async () => {
    answer = vi.fn();
    const result = await call("/api/demo/reset", { method: "POST", headers: { origin: "https://bad.example" } });
    expect(result.status).toBe(403);
    expect(answer).not.toHaveBeenCalled();
  });

  it("sends live updates at once", async () => {
    answer = (_, response) => { response.writeHead(200, { "content-type": "text/event-stream" }).write("data: 1\n\n"); }; // never ends
    const stop = new AbortController();
    const result = await call("/api/live", { signal: stop.signal });
    const first = await result.body!.getReader().read();
    expect(new TextDecoder().decode(first.value)).toBe("data: 1\n\n");
    expect(result.headers.get("cache-control")).toContain("no-transform");
    stop.abort();
  });

  it("says that the backend is not running", async () => {
    vi.stubEnv("BACKEND_URL", "http://127.0.0.1:9");
    const result = await call("/api/cases");
    expect(result.status).toBe(502);
    expect((await result.json()).code).toBe("offline");
    expect(printed[0]).toContain("502");
  });
});
