/** One line in the frontend terminal for each API call, in development and in production. */
export function logCall(method: string, path: string, status: number, started: number, reason = "") {
  const time = new Date().toLocaleTimeString("en-GB");
  const line = `${time} [api] ${method} ${path} ${status} in ${Date.now() - started} ms${reason && `. ${reason}`}`;
  if (status >= 500) console.error(line);
  else if (status >= 400) console.warn(line);
  else console.log(line);
}
