/**
 * File:    src/features/cases/components/evidence/Evidence.tsx
 * Feature: cases
 * Moved:   from src/features/case/evidence/Evidence.tsx. Only the imports changed.
 */
import { casesApi } from "@/api/cases/requests";
import type { CaseDetail } from "@/api/cases/types";
import { useSend } from "@/api/core/useSend";
import { DelayChart } from "@/components/charts/DelayChart";
import { Button } from "@/components/ui/Button";
import { Notice, Problem } from "@/components/ui/Status";
import { minutesBetween, money, time } from "@/lib/format";
import "./evidence.css";

export function Evidence({ data: c }: { data: CaseDetail }) {
  const answer = useSend();
  const flow = c.expected;
  if (!flow) return null;
  const waited = flow.status === "open" ? minutesBetween(flow.due_at, c.now) : 0;
  return (
    <div className="evidence">
      <div>
        <dl className="facts-list">
          <dt>Reference</dt><dd>{flow.reference}</dd>
          <dt>From</dt><dd>{flow.party}</dd>
          <dt>Expected</dt><dd>{money(flow.amount, c.currency)} at {time(flow.due_at)}</dd>
          <dt>Arrived</dt><dd>{money(flow.settled, c.currency)}</dd>
          {waited > 0 && <><dt>Late by</dt><dd>{waited} min</dd></>}
          <dt>Clearing agent</dt><dd>{flow.clearing_agent}</dd>
        </dl>
        {c.suggested_matches.map((m) => (
          <Notice key={m.id} tone="blue">
            {money(m.amount, c.currency)} arrived with reference {m.reference}. Is it this money? Reason: {m.rule}.
            {c.can.match && (
              <div className="row match">
                <Button disabled={answer.isPending} onClick={() => answer.mutate(() => casesApi.answerMatch(c.id, m.id, true))}>Yes, count it</Button>
                <Button disabled={answer.isPending} onClick={() => answer.mutate(() => casesApi.answerMatch(c.id, m.id, false))}>No</Button>
              </div>
            )}
          </Notice>
        ))}
        <Problem error={answer.error} />
      </div>
      {c.past_delays.length > 0 && (
        <div>
          <h3 className="evidence-head">How late {flow.party} was before</h3>
          <DelayChart delays={c.past_delays} waited={waited} />
        </div>
      )}
    </div>
  );
}
