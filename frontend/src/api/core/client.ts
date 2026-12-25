/** The only place in the browser that sends a request. The files in the other folders of src/api use it. */
import { ApiError } from "./errors";

async function call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  let answer: Response;
  try {
    answer = await fetch(`/api${path}`, { method, ...content(body) });
  } catch {
    throw new ApiError("CLEM cannot be reached. Is it still running?", 0, "offline");
  }
  const data = await answer.json().catch(() => null);
  if (!answer.ok) {
    throw new ApiError(data?.message ?? "Something went wrong. Please try again.", answer.status, data?.code ?? "", data?.remaining_gap, data?.problems);
  }
  return data as T;
}

/** A file goes as it is. Everything else goes as JSON. */
function content(body: unknown): RequestInit {
  if (body === undefined) return {};
  if (body instanceof Blob) return { body, headers: { "Content-Type": "application/octet-stream" } };
  return { body: JSON.stringify(body), headers: { "Content-Type": "application/json" } };
}

export const get = <T>(path: string) => call<T>("GET", path);
export const post = <T = { ok: boolean }>(path: string, body: unknown = {}) => call<T>("POST", path, body);
