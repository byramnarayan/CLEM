import type { Note } from "@/api/core/types";
import "./explain.css";

/** The rule in words, the numbers used this time, and one thing the figure does not know. */
export function HowCalculated({ notes }: { notes: Note[] }) {
  if (notes.length === 0) return null;
  return (
    <details className="explain">
      <summary>How is this calculated?</summary>
      <div className="explain-list">
        {notes.map((n) => (
          <details key={n.title}>
            <summary>{n.title}</summary>
            <p>{n.formula}</p>
            <table>
              <tbody>{n.figures.map((f) => <tr key={f.name}><td>{f.name}</td><td className="number">{f.value}</td></tr>)}</tbody>
            </table>
            <p className="small soft"><strong>What it does not know:</strong> {n.limit}</p>
          </details>
        ))}
      </div>
    </details>
  );
}
