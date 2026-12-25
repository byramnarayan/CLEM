/**
 * File:    src/features/cases/components/decision/FundingCheck.tsx
 * Feature: cases
 * Purpose: Approved funding that no bank record shows. The senior asks the lender and writes down the answer.
 */
import { type FormEvent, useState } from "react";
import { casesApi } from "@/api/cases/requests";
import type { CaseDetail } from "@/api/cases/types";
import { useSend } from "@/api/core/useSend";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Notice, Problem } from "@/components/ui/Status";
import { money, time } from "@/lib/format";

export function FundingCheck({ data: c }: { data: CaseDetail }) {
  if (c.funding_to_confirm.length === 0) return null;
  return (
    <Panel title="Funding not confirmed">
      <div className="stack">
        {c.funding_to_confirm.map((f) => (
          <div key={f.id} className="stack">
            <Notice tone="red">
              No bank record shows the {money(f.amount, c.currency)} of {f.reference}, expected at {time(f.due_at)}.
              It is not cash yet, and it cannot be borrowed again.
            </Notice>
            {c.can.confirm_funding ? <Answer caseId={c.id} fundingId={f.id} /> : <p className="soft">The senior asks the lender.</p>}
          </div>
        ))}
      </div>
    </Panel>
  );
}

function Answer({ caseId, fundingId }: { caseId: number; fundingId: number }) {
  const [paid, setPaid] = useState<boolean | null>(null);
  const [contact, setContact] = useState("");
  const [reason, setReason] = useState("");
  const send = useSend();
  function submit(event: FormEvent) {
    event.preventDefault();
    if (paid !== null) send.mutate(() => casesApi.answerLender(caseId, fundingId, { paid, contact, reason }));
  }
  return (
    <form className="stack" onSubmit={submit}>
      <label className="choice">
        <input type="radio" name={`paid-${fundingId}`} required checked={paid === false} onChange={() => setPaid(false)} />
        {" "}The lender did not pay. The amount is missing again.
      </label>
      <label className="choice">
        <input type="radio" name={`paid-${fundingId}`} checked={paid === true} onChange={() => setPaid(true)} />
        {" "}The lender says it paid. Wait for the bank record.
      </label>
      <label>Who did you speak to?
        <input type="text" value={contact} onChange={(e) => setContact(e.target.value)} required minLength={2} maxLength={80} />
      </label>
      <label>What did they say?
        <input type="text" value={reason} onChange={(e) => setReason(e.target.value)} required minLength={3} />
      </label>
      <Problem error={send.error} />
      <div><Button type="submit" kind="main" disabled={send.isPending}>{send.isPending ? "Saving…" : "Save the answer"}</Button></div>
    </form>
  );
}
