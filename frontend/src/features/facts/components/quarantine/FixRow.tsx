/**
 * File:    src/features/facts/components/quarantine/FixRow.tsx
 * Feature: facts
 * Purpose: Correct one row. It passes the same checks as every row of a file, or it keeps waiting.
 */
import { type FormEvent, useState } from "react";
import { useSend } from "@/api/core/useSend";
import { feedsApi } from "@/api/feeds/requests";
import type { UploadAnswer, WaitingRow } from "@/api/feeds/types";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Problem } from "@/components/ui/Status";

export function FixRow({ row, onClose }: { row: WaitingRow; onClose: () => void }) {
  const [values, setValues] = useState(() => Object.fromEntries(row.values.map((v) => [v.column, v.value])));
  const send = useSend<UploadAnswer>((answer) => { if (answer.saved) onClose(); });
  const problems = send.data && !send.data.saved ? send.data.problems : row.problems;
  function submit(event: FormEvent) {
    event.preventDefault();
    send.mutate(() => feedsApi.fixRow(row.id, values));
  }
  return (
    <Dialog title={`Row ${row.line} of ${row.file}`} side onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <p className="small soft">Numbers are written like {row.number_format}. The row loads only when every value is right.</p>
        {row.values.map((v) => {
          const wrong = problems.filter((p) => p.column === v.column);
          return (
            <label key={v.column}>{v.column}{!v.required && " (can be empty)"}
              <input type="text" maxLength={200} value={values[v.column] ?? ""} aria-invalid={wrong.length > 0} title={v.help}
                onChange={(e) => setValues({ ...values, [v.column]: e.target.value })} />
              {wrong.map((p) => <span key={p.fix} className="problem">{p.fix}</span>)}
            </label>
          );
        })}
        {problems.filter((p) => !row.values.some((v) => v.column === p.column)).map((p) => <p key={p.fix} className="problem">{p.fix}</p>)}
        <Problem error={send.error} />
        <div><Button type="submit" kind="main" disabled={send.isPending}>{send.isPending ? "Checking…" : "Check and load"}</Button></div>
      </form>
    </Dialog>
  );
}
