/**
 * File:    src/features/cases/components/review/MatchAnswer.tsx
 * Feature: cases
 * Purpose: A person says if a suggested match is right. A no needs a reason. Used on the case and on the bank entry.
 */
import { useState } from "react";
import { casesApi } from "@/api/cases/requests";
import { useSend } from "@/api/core/useSend";
import { Button } from "@/components/ui/Button";
import { Problem } from "@/components/ui/Status";

export function MatchAnswer({ id }: { id: number }) {
  const [refusing, setRefusing] = useState(false);
  const [reason, setReason] = useState("");
  const send = useSend();
  const answer = (approve: boolean) => send.mutate(() => casesApi.answerMatch(id, approve, reason));
  return (
    <div className="stack match">
      {refusing ? (
        <form className="stack" onSubmit={(event) => { event.preventDefault(); answer(false); }}>
          <label>Why is it not this money?
            <input type="text" value={reason} onChange={(event) => setReason(event.target.value)} required minLength={3} maxLength={400} />
          </label>
          <div className="row">
            <Button type="submit" kind="main" disabled={send.isPending}>Save: it is not this money</Button>
            <Button kind="link" onClick={() => setRefusing(false)}>Go back</Button>
          </div>
        </form>
      ) : (
        <div className="row">
          <Button kind="main" disabled={send.isPending} onClick={() => answer(true)}>Yes, count it</Button>
          <Button disabled={send.isPending} onClick={() => setRefusing(true)}>No…</Button>
        </div>
      )}
      <Problem error={send.error} />
    </div>
  );
}
