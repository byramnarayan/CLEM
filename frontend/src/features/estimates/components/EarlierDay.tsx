/**
 * File:    src/features/estimates/components/EarlierDay.tsx
 * Feature: estimates
 * Purpose: The cash of an earlier day of a live system. It can only be read.
 */
import { useEarlierPosition } from "@/api/position/hooks";
import type { EarlierAccount } from "@/api/position/types";
import { DayPicker } from "@/components/days/DayPicker";
import { Badge } from "@/components/ui/Badge";
import { Panel } from "@/components/ui/Panel";
import { Empty, Loaded } from "@/components/ui/Status";
import { date, exactMoney, time } from "@/lib/format";
import { OPENING } from "../services/opening";

export function EarlierDay({ day }: { day: string }) {
  return (
    <div className="stack">
      <div className="row between"><h1>Cash position on {date(day)}</h1><DayPicker /></div>
      <Loaded query={useEarlierPosition(day)}>
        {({ accounts }) => accounts.length ? <>{accounts.map((a) => <Account key={a.id} account={a} />)}</> : <Panel><Empty>No account had a business day on this date.</Empty></Panel>}
      </Loaded>
    </div>
  );
}

function Account({ account: a }: { account: EarlierAccount }) {
  const [words, tone] = OPENING[a.state];
  return (
    <Panel>
      <div className="row between"><h2>{a.name}</h2><Badge tone={tone}>{words}</Badge></div>
      <dl className="figures">
        <div><dt>Opening balance</dt><dd>{exactMoney(a.opening, a.currency)}</dd></div>
        <div className="figure-main"><dt>Closing balance</dt><dd>{a.closing === null ? "still open" : exactMoney(a.closing, a.currency)}</dd></div>
        {a.bank_figure !== null && <div><dt>The bank opened with</dt><dd>{exactMoney(a.bank_figure, a.currency)}</dd></div>}
      </dl>
      {a.correction !== 0 && <p className="small soft">{a.answered_by} took the figure of the bank, a difference of {exactMoney(a.correction, a.currency)}.</p>}
      <div className="scroll-x">
        <table>
          <thead><tr><th>Time</th><th>What the bank booked</th><th className="number">Amount</th><th>State</th></tr></thead>
          <tbody>
            {a.entries.map((e) => <tr key={e.id}><td>{time(e.at)}</td><td>{e.reference}</td><td className="number">{e.direction === "in" ? "+" : "−"}{exactMoney(e.amount, a.currency)}</td><td>{e.status.replace("_", " ")}</td></tr>)}
            {a.entries.length === 0 && <tr><td colSpan={4} className="soft">The bank booked nothing on this day.</td></tr>}
          </tbody>
        </table>
      </div>
      {a.flows.length > 0 && (
        <details>
          <summary>The plan of this day ({a.flows.length})</summary>
          <ul>{a.flows.map((f) => <li key={f.id}>{time(f.due_at)}, {f.direction === "in" ? "from" : "to"} {f.party}, {exactMoney(f.amount, a.currency)}, {f.reference}: {f.status}</li>)}</ul>
        </details>
      )}
    </Panel>
  );
}
