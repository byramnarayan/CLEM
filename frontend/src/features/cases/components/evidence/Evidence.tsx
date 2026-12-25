/**
 * File:    src/features/cases/components/evidence/Evidence.tsx
 * Feature: cases
 * Moved:   from src/features/case/evidence/Evidence.tsx. Only the imports changed.
 */
import type { CaseDetail } from "@/api/cases/types";
import { DelayChart } from "@/components/charts/DelayChart";
import { historyWords } from "@/components/ui/DataOrigin";
import { Notice } from "@/components/ui/Status";
import { minutesBetween, money, time } from "@/lib/format";
import { MatchAnswer } from "../review/MatchAnswer";
import "./evidence.css";

export function Evidence({ data: c }: { data: CaseDetail }) {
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
            {money(m.amount, c.currency)} arrived with reference {m.reference}. Is it this money? Rule: {m.rule}.{m.reason && ` ${m.reason}`}
            {c.can.match && <MatchAnswer id={m.id} />}
          </Notice>
        ))}
      </div>
      {c.past_delays.length > 0 && (
        <div>
          <h3 className="evidence-head">How late {flow.party} was before</h3>
          <DelayChart delays={c.past_delays} waited={waited} />
          {c.past_delays_from && <p className="small soft">This is {historyWords(c.past_delays_from, c.past_delays.length)}.</p>}
        </div>
      )}
    </div>
  );
}
