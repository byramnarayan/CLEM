/** Only these headers pass. Everything else stays where it is. */
const TO_BACKEND = ["accept", "content-type", "cookie", "last-event-id"];
const TO_BROWSER = ["content-type", "content-disposition", "cache-control", "retry-after"];

function pick(from: Headers, names: string[]): Headers {
  const picked = new Headers();
  for (const name of names) {
    const value = from.get(name);
    if (value !== null) picked.set(name, value);
  }
  return picked;
}

export const forBackend = (request: Headers) => pick(request, TO_BACKEND);

export function forBrowser(answer: Headers): Headers {
  const headers = pick(answer, TO_BROWSER);
  for (const cookie of answer.getSetCookie()) headers.append("set-cookie", cookie);
  // Live updates must arrive at once, so nothing on the way may collect or compress them.
  if (headers.get("content-type")?.startsWith("text/event-stream")) headers.set("cache-control", "no-cache, no-transform");
  return headers;
}

/** Another website must not send changes in the name of a signed-in person. */
export function fromAnotherSite(request: Request): boolean {
  const origin = request.headers.get("origin");
  if (request.method === "GET" || !origin) return false;
  const host = request.headers.get("x-forwarded-host") ?? request.headers.get("host");
  return !URL.canParse(origin) || new URL(origin).host !== host;
}
