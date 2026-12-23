import type { ReactNode } from "react";
import "./ui.css";

/** Shows an error from the server. It stays until the next try. */
export function Problem({ error }: { error: Error | null }) {
  return error ? <p className="problem" role="alert">{error.message}</p> : null;
}

export function Notice({ tone, children }: { tone: "amber" | "blue" | "red" | "green"; children: ReactNode }) {
  return <div className={`notice notice-${tone}`}>{children}</div>;
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="empty">{children}</p>;
}

/** One place for "loading", "failed" and "here it is". */
export function Loaded<T>({ query, children }: {
  query: { data: T | undefined; error: Error | null }; children: (data: T) => ReactNode;
}) {
  if (query.data !== undefined) return <>{children(query.data)}</>;
  return query.error ? <Problem error={query.error} /> : <Empty>Loading…</Empty>;
}
