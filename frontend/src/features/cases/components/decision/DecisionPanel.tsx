/**
 * File:    src/features/cases/components/decision/DecisionPanel.tsx
 * Feature: cases
 * Moved:   from src/features/case/decision/DecisionPanel.tsx. Only the imports changed.
 */
import Link from "next/link";
import { useState } from "react";
import { casesApi } from "@/api/cases/requests";
import type { CaseDetail } from "@/api/cases/types";
import { ApiError } from "@/api/core/errors";
import { useSend } from "@/api/core/useSend";
import { Badge, type Tone } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Panel } from "@/components/ui/Panel";
import { ReasonForm } from "@/components/ui/ReasonForm";
import { Notice, Problem } from "@/components/ui/Status";
import { money, time } from "@/lib/format";
import { PartList } from "../../../decision/components/plan/PartList";
import { ProposeForm } from "./ProposeForm";

const STATUS: Record<string, [string, Tone]> = {
  pending: ["Waiting for approval", "amber"], approved: ["Approved", "green"], rejected: ["Rejected", "red"],
  stale: ["Out of date", "grey"], failed: ["Funding did not arrive", "red"],
  not_confirmed: ["Approved, funding not confirmed", "red"], replaced: ["Replaced by a newer decision", "grey"],
};

/** When the card has changed, the new one is already on the screen. So say what is still missing now. */
function Refused({ error, currency }: { error: Error | null; currency: string }) {
  const gap = error instanceof ApiError ? error.remainingGap : undefined;
  return (
    <>
      <Problem error={error} />
      {gap !== undefined && <p className="small">Nothing was saved. The card now shows a gap of {money(gap, currency)}.</p>}
    </>
  );
}

/** Two people: one proposes, a different one approves. */
export function DecisionPanel({ data: c }: { data: CaseDetail }) {
  const [rejecting, setRejecting] = useState(false);
  const answer = useSend(() => setRejecting(false));
  const accept = useSend();
  const propose = useSend();
  const send = (approve: boolean, reason = "") => {
    const proposal = c.can.answer;
    const card_version = c.card?.version;
    if (proposal && card_version) answer.mutate(() => casesApi.answerProposal(c.id, proposal, { card_version, plan_version: c.plan_version, approve, reason }));
  };
  const nothingYet = c.proposals.length === 0 && !c.can.propose && !c.can.accept;
  if (nothingYet && (c.step === "closed" || !c.card?.options.length)) return null;
  return (
    <Panel title="Decision">
      <div className="stack">
        {c.out_of_date && c.step !== "closed" && <Notice tone="amber">{c.out_of_date}</Notice>}
        {c.proposals.map((p) => {
          const [words, tone] = STATUS[p.status];
          return (
            <div key={p.id} className="proposal">
              <div className="row between"><strong>{p.label}</strong><Badge tone={tone}>{words}</Badge></div>
              {p.parts && <PartList parts={p.parts} currency={c.currency} />}
              <p className="small soft">
                Proposed by {p.proposed_by.name} at {time(p.proposed_at)}.{p.reason && ` Reason: ${p.reason}`}
                {p.decided_by && ` ${p.status === "rejected" ? "Rejected" : "Approved"} by ${p.decided_by.name} at ${time(p.decided_at)}.`}
                {p.decision_reason && ` ${p.decision_reason}`}
              </p>
            </div>
          );
        })}
        {c.can.answer && c.approved_today && (
          <p className="small soft">You approved {money(c.approved_today.total, c.currency)} of {money(c.approved_today.limit, c.currency)} today.</p>
        )}
        {c.linked_cases.length > 0 && c.plan_version !== null && (
          <p className="small">One decision covers this case and {c.linked_cases.map((l, i) => (
            <span key={l.id}>{i > 0 && ", "}<Link href={`/cases/${l.id}`}>{l.title}</Link></span>
          ))}.</p>
        )}
        {c.can.answer && (
          <div className="row">
            <Button kind="main" disabled={answer.isPending} onClick={() => send(true)}>{answer.isPending ? "Saving…" : "Approve"}</Button>
            <Button disabled={answer.isPending} onClick={() => setRejecting(true)}>Reject</Button>
          </div>
        )}
        <Refused error={rejecting ? null : answer.error ?? propose.error} currency={c.currency} />
        {c.can.propose && c.card && <ProposeForm key={c.card.version} id={c.id} card={c.card} planVersion={c.plan_version} send={propose} />}
        {nothingYet && <p className="soft">A treasurer proposes first. Then a different person approves.</p>}
        {c.can.accept && (
          <div className="stack">
            <p>The bank record confirms the result. You can close this case.</p>
            <div><Button kind="main" disabled={accept.isPending} onClick={() => accept.mutate(() => casesApi.accept(c.id))}>Close the case</Button></div>
            <Problem error={accept.error} />
          </div>
        )}
      </div>
      {rejecting && (
        <Dialog title="Reject this proposal" onClose={() => setRejecting(false)}>
          <ReasonForm label="Why? The treasurer will see this." action="Reject" danger busy={answer.isPending} error={answer.error}
            onSend={(text) => send(false, text)} />
        </Dialog>
      )}
    </Panel>
  );
}
