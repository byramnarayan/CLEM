/**
 * File:    src/features/cases/components/review/OwnQuestions.tsx
 * Feature: cases
 * Purpose: Two cases that end with one answer: the bank opens with another balance, or a payment may be planned twice.
 */
import { useState } from "react";
import { casesApi } from "@/api/cases/requests";
import type { CaseDetail } from "@/api/cases/types";
import { useSend } from "@/api/core/useSend";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Problem } from "@/components/ui/Status";
import { exactMoney } from "@/lib/format";

interface Choice { words: string; send: (reason: string) => Promise<unknown> }

function Ask({ title, facts, choices, may, who }: { title: string; facts?: [string, string][]; choices: Choice[]; may: boolean; who: string }) {
  const [reason, setReason] = useState("");
  const send = useSend();
  return (
    <Panel title={title}>
      <div className="stack">
        {facts && <table><tbody>{facts.map(([name, value]) => <tr key={name}><th>{name}</th><td className="number">{value}</td></tr>)}</tbody></table>}
        {may ? (
          <>
            <label>Reason<input type="text" maxLength={400} value={reason} onChange={(e) => setReason(e.target.value)} /></label>
            <div className="row">{choices.map((c) => <Button key={c.words} disabled={send.isPending || !reason.trim()} onClick={() => send.mutate(() => c.send(reason))}>{c.words}</Button>)}</div>
          </>
        ) : <p className="soft">{who}</p>}
        <Problem error={send.error} />
      </div>
    </Panel>
  );
}

export function OwnQuestions({ data: c }: { data: CaseDetail }) {
  const d = c.opening_difference;
  if (d) {
    return <Ask title="Which opening balance is right?" may={c.can.answer_difference} who="Only the on-call senior can answer. Ask the bank first."
      facts={[["CLEM worked out", exactMoney(d.clem, c.currency)], ["The bank says", exactMoney(d.bank, c.currency)], ["Difference", exactMoney(d.difference, c.currency)]]}
      choices={[{ words: "The bank is right", send: (r) => casesApi.answerDifference(c.id, "bank", r) }, { words: "Keep our balance", send: (r) => casesApi.answerDifference(c.id, "clem", r) }]} />;
  }
  if (c.type !== "payout_twice" || c.step === "closed") return null;
  return <Ask title="Is it one payment, or two?" may={c.can.answer_twice} who="An analyst, a treasurer or the on-call senior can answer."
    choices={[{ words: "One payment. Count it once", send: (r) => casesApi.answerTwice(c.id, true, r) }, { words: "Two payments. Count both", send: (r) => casesApi.answerTwice(c.id, false, r) }]} />;
}
