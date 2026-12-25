/**
 * File:    src/features/facts/components/upload/UploadResult.tsx
 * Feature: facts
 * Moved:   from src/features/feeds/upload/UploadResult.tsx. Only the imports changed.
 */
import Link from "next/link";
import type { UploadAnswer } from "@/api/feeds/types";
import { Notice } from "@/components/ui/Status";
import { type Kind, needsApproval, rowCount } from "../../services/uploads";

export function UploadResult({ answer: a, kind }: { answer: UploadAnswer; kind: Kind }) {
  const known = a.already_known > 0 ? ` ${a.already_known} came before and ${a.already_known === 1 ? "is" : "are"} not counted again.` : "";
  return (
    <div className="stack">
      <Summary answer={a} kind={kind} known={known} />
      {a.needs_answer > 0 && <Notice tone="blue">{rowCount(a.needs_answer)} {a.saved ? "loaded but not counted" : "will load but not count"} before a person answers a question: the bank is not known, or the money is of an earlier day. {a.saved && <Link href="/feeds?tab=entries&state=needs_answer">Open the questions</Link>}</Notice>}
      {a.problems.length > 0 && (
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
      )}
      {a.problems.length < a.problem_count && <p className="small soft">Only the first {a.problems.length} are shown.</p>}
    </div>
  );
}

function Summary({ answer: a, kind, known }: { answer: UploadAnswer; kind: Kind; known: string }) {
  if (a.saved) {
    return (
      <>
        {(a.new > 0 || a.quarantined === 0) && <Notice tone="green">Loaded. {rowCount(a.new)} {a.new === 1 ? "is" : "are"} new.{known}{a.cleared > 0 && ` ${rowCount(a.cleared)} left the quarantine.`}</Notice>}
        {a.waits_for_approval > 0 && <Notice tone="amber">CLEM does not use {a.waits_for_approval === 1 ? "it" : "them"} yet. A senior must approve first. <Link href="/settings?part=reference">Open Banks and accounts</Link></Notice>}
        {a.quarantined > 0 && <Notice tone="amber">{rowCount(a.quarantined)} with a mistake {a.quarantined === 1 ? "waits" : "wait"} in quarantine and never {a.quarantined === 1 ? "counts" : "count"}. <Link href="/feeds?tab=quarantine">Open the quarantine</Link></Notice>}
      </>
    );
  }
  if (a.refused) {
    return <Notice tone="red">{a.problem_count} {a.problem_count === 1 ? "mistake" : "mistakes"} found, so nothing can load. {needsApproval(kind) ? "This kind of file must be right as a whole." : "Every row has one. Did you choose the right kind of file and number format?"}</Notice>;
  }
  if (a.quarantined > 0) return <Notice tone="amber">{rowCount(a.new)} can load. {rowCount(a.quarantined)} with a mistake will wait in quarantine. Nothing is loaded yet.{known}</Notice>;
  if (a.new === 0) return <Notice tone="blue">Everything in this file was loaded before, so there is nothing to do.</Notice>;
  return <Notice tone="blue">{a.rows === 1 ? "The row is right" : `All ${a.rows} rows are right`}. Nothing is loaded yet.{known}</Notice>;
}
