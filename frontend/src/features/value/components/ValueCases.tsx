/**
 * File:    src/features/value/components/ValueCases.tsx
 * Feature: value
 * Moved:   from src/features/value/ValueCases.tsx. Only the imports changed.
 */
import Link from "next/link";
import type { ValueCase, ValueResult } from "@/api/value/types";
import { Badge, type Tone } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { exactMoney, span } from "@/lib/format";

const RESULTS: Record<ValueResult, [string, Tone]> = {
  avoided: ["Payment saved", "green"], not_needed: ["Paid, not needed", "amber"], missed: ["Payment missed", "red"],
  no_cost: ["Money came, no cost", "blue"], not_known: ["Not known yet", "grey"],
};

interface Props { rows: ValueCase[]; only: { name: string; cases: number[] } | null; onClear: () => void }

export function ValueCases({ rows, only, onClear }: Props) {
  const shown = only ? rows.filter((r) => only.cases.includes(r.id)) : rows;
  return (
    <Panel title={only ? `Cases behind: ${only.name}` : "Every case that put a payment at risk"}
      side={only && <Button kind="link" onClick={onClear}>Show all</Button>}>
      <div className="scroll-x">
        <table>
          <thead>
            <tr>
              <th>Case</th><th>Result</th><th className="number">Cash at risk</th><th className="number">Cost if missed</th>
              <th className="number">Cost of the fix</th><th className="number">Cost avoided</th><th className="number">Time to decide</th>
            </tr>
          </thead>
          <tbody>{shown.map((r) => <Row key={`${r.id}-${r.payment}`} row={r} main={rows.find((x) => x.id === r.counted_with && x.payment === r.payment)} />)}</tbody>
        </table>
      </div>
    </Panel>
  );
}

/** A case that shares its payment with another case shows the result of that payment. */
function Row({ row: r, main }: { row: ValueCase; main?: ValueCase }) {
  const [words, tone] = RESULTS[(main ?? r).result];
  const amount = (value: number) => exactMoney(value, r.currency);
  if (r.counted_with !== null) {
    return (
      <tr>
        <td><Link href={`/cases/${r.id}`}>{r.title}</Link></td><td><Badge tone={tone}>{words}</Badge></td>
        <td colSpan={5} className="small soft">Same payment as <Link href={`/cases/${r.counted_with}`}>case {r.counted_with}</Link>, so it is counted there.</td>
      </tr>
    );
  }
  return (
    <tr>
      <td>
        <Link href={`/cases/${r.id}`}>{r.title}</Link>
        <div className="small soft">{r.payment}{r.decision && `: ${r.decision}`}{r.proposed_by && `. Proposed by ${r.proposed_by}`}{r.approved_by && `, approved by ${r.approved_by}`}</div>
      </td><td><Badge tone={tone}>{words}</Badge></td>
      <td className="number">{amount(r.shortfall)}</td><td className="number">{amount(r.cost_if_missed)}</td>
      <td className="number">{r.funded ? amount(r.cost_of_fix) : "None"}</td>
      <td className="number">{r.result === "not_known" ? "Not known yet" : amount(r.cost_avoided)}</td>
      <td className="number">{r.minutes_to_decide === null ? "No decision" : span(r.minutes_to_decide)}</td>
    </tr>
  );
}
