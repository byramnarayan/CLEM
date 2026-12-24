/**
 * File:    src/features/facts/components/upload/UploadResult.tsx
 * Feature: facts
 * Moved:   from src/features/feeds/upload/UploadResult.tsx. Only the imports changed.
 */
import type { UploadAnswer } from "@/api/feeds/types";
import { Notice } from "@/components/ui/Status";

export function UploadResult({ answer: a }: { answer: UploadAnswer }) {
  const known = a.already_known > 0 ? ` ${a.already_known} came before and ${a.already_known === 1 ? "is" : "are"} not counted again.` : "";
  if (a.saved) return <Notice tone="green">Loaded. {a.new} new {a.new === 1 ? "row" : "rows"}.{known}</Notice>;
  if (a.problem_count === 0 && a.new === 0) return <Notice tone="blue">Everything in this file was loaded before, so there is nothing to do.</Notice>;
  if (a.problem_count === 0) return <Notice tone="blue">All {a.rows} rows are right. Nothing is loaded yet.{known}</Notice>;
  return (
    <div className="stack">
      <Notice tone="red">{a.problem_count} {a.problem_count === 1 ? "mistake" : "mistakes"} found. Nothing was loaded. Fix the file and check it again.</Notice>
      <div className="scroll-x">
        <table>
          <thead><tr><th>Row</th><th>Column</th><th>What the file has</th><th>How to fix it</th></tr></thead>
          <tbody>
            {a.problems.map((p) => (
              <tr key={`${p.row} ${p.column} ${p.fix}`}><td>{p.row}</td><td>{p.column}</td><td>{p.value || <span className="soft">empty</span>}</td><td>{p.fix}</td></tr>
            ))}
          </tbody>
        </table>
      </div>
      {a.problems.length < a.problem_count && <p className="small soft">Only the first {a.problems.length} are shown.</p>}
    </div>
  );
}
