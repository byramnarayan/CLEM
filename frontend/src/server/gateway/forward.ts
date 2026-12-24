import "server-only";
import { backendUrl, LIVE_PATH, LONGEST_WAIT_MS } from "./config";
import { forBackend, forBrowser, fromAnotherSite } from "./headers";
import { logCall } from "./log";

const refuse = (status: number, code: string, message: string) => Response.json({ message, code }, { status });

/** Passes one call to FastAPI and its answer back. It writes one line in the terminal, with the reason of a failure. */
export async function forward(request: Request): Promise<Response> {
  const started = Date.now();
  const { pathname, search } = new URL(request.url);
  const log = (status: number, reason?: string) => logCall(request.method, pathname, status, started, reason);

  if (fromAnotherSite(request)) {
    log(403, "The call came from another website.");
    return refuse(403, "other_site", "This call came from another website.");
  }
  try {
    const answer = await fetch(backendUrl() + pathname + search, {
      method: request.method,
      headers: forBackend(request.headers),
      body: request.body,
      signal: pathname === LIVE_PATH ? request.signal : AbortSignal.any([request.signal, AbortSignal.timeout(LONGEST_WAIT_MS)]),
      cache: "no-store",
      redirect: "error",
      ...(request.body && { duplex: "half" }), // the body is passed on while it arrives
    } as RequestInit);
    const headers = forBrowser(answer.headers);
    if (answer.ok) {
      log(answer.status);
      return new Response(answer.body, { status: answer.status, headers });
    }
    const text = await answer.text();
    log(answer.status, reasonIn(text));
    return new Response(text, { status: answer.status, headers });
  } catch (error) {
    return failed(error as Error, request, log);
  }
}

function failed(error: Error, request: Request, log: (status: number, reason?: string) => void): Response {
  if (request.signal.aborted) return new Response(null, { status: 499 }); // the person left the page
  if (error.name === "TimeoutError") {
    log(504, `The backend gave no answer in ${LONGEST_WAIT_MS / 1000} seconds.`);
    return refuse(504, "too_slow", "CLEM is taking too long. Please try again.");
  }
  const cause = error.cause instanceof Error ? error.cause : error;
  const down = "code" in cause && cause.code === "ECONNREFUSED";
  log(502, down ? `The backend is not running at ${backendUrl()}. Start it in the backend folder.` : cause.message);
  return refuse(502, "offline", "CLEM's backend cannot be reached. Is it still running?");
}

/** FastAPI answers with a message. Anything else is shown as it came, but short. */
function reasonIn(text: string): string {
  try {
    return JSON.parse(text).message ?? text.slice(0, 300);
  } catch {
    return text.slice(0, 300);
  }
}
