/**
 * File:    src/features/settings/components/reference/WaitingChanges.tsx
 * Feature: settings
 * Purpose: What waits for a senior. The person who loaded it cannot approve it.
 */
import { useState } from "react";
import { useSend } from "@/api/core/useSend";
import { settingsApi } from "@/api/settings/requests";
import type { ReferenceChange } from "@/api/settings/types";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Problem } from "@/components/ui/Status";
import { dateTime } from "@/lib/format";
import { changeWord, differences, ONE, recordName } from "../../services/reference";

export function WaitingChanges({ changes, mayApprove }: { changes: ReferenceChange[]; mayApprove: boolean }) {
  const [reason, setReason] = useState("");
  const send = useSend(() => setReason(""));
  if (!changes.length) return null;
  const mine = changes.filter((c) => c.may_answer);
  const answer = (rows: ReferenceChange[], approve: boolean) => send.mutate(() => settingsApi.answerReference(rows.map((c) => c.id), approve, reason));
  return (
    <section className="stack">
      <h2>Waiting for a senior ({changes.length})</h2>
      <div className="scroll-x">
        <table>
          <tbody>
            {changes.map((c) => (
              <tr key={c.id}>
                <td><strong>{changeWord(c)} {ONE[c.kind]}: {recordName(c.kind, c.new)}</strong>
                  {c.kind !== "aliases" && !c.new.taken_away && <div className="small">{differences(c).join(". ")}</div>}
                  <div className="small soft">Loaded by {c.loaded_by}, {dateTime(c.loaded_at)}{c.file ? `, from ${c.file}` : ", on this screen"}</div></td>
                <td>{c.may_answer ? (
                  <div className="row">
                    <Button disabled={send.isPending} onClick={() => answer([c], true)}>Approve</Button>
                    <Button disabled={send.isPending} onClick={() => answer([c], false)}>Reject</Button>
                  </div>
                ) : <Badge tone="amber">{mayApprove ? "You loaded this" : "Waiting"}</Badge>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {mine.length > 0 && (
        <div className="row">
          <label>Reason (needed to reject)<input type="text" maxLength={400} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
          {mine.length > 1 && <Button kind="main" disabled={send.isPending} onClick={() => answer(mine, true)}>Approve all {mine.length}</Button>}
        </div>
      )}
      <Problem error={send.error} />
    </section>
  );
}
