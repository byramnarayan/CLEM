import type { ReactNode } from "react";
import "./ui.css";

export type Tone = "red" | "amber" | "green" | "blue" | "teal" | "grey";

export function Badge({ tone = "grey", children }: { tone?: Tone; children: ReactNode }) {
  return <span className={`badge badge-${tone}`}>{children}</span>;
}
