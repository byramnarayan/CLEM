/** The only place that talks to the server. */
export class ApiError extends Error {
  constructor(message: string, readonly status: number, readonly code: string) {
    super(message);
  }
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  const file = body instanceof Blob;
  let answer: Response;
  try {
    answer = await fetch(`/api${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": file ? "application/octet-stream" : "application/json" },
      body: body === undefined ? undefined : file ? body : JSON.stringify(body),
    });
  } catch {
    throw new ApiError("CLEM cannot be reached. Is it still running?", 0, "offline");
  }
  const data = await answer.json().catch(() => null);
  if (!answer.ok) {
    throw new ApiError(data?.message ?? "Something went wrong. Please try again.", answer.status, data?.code ?? "");
  }
  return data as T;
}

export const get = <T>(path: string) => call<T>("GET", path);
export const post = <T = { ok: boolean }>(path: string, body: unknown = {}) => call<T>("POST", path, body);
