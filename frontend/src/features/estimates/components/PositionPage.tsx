/**
 * File:    src/features/estimates/components/PositionPage.tsx
 * Feature: estimates
 * Moved:   from src/features/position/PositionPage.tsx. Only the imports changed.
 */
"use client";

import { usePosition } from "@/api/position/hooks";
import type { AccountView, Flow } from "@/api/position/types";
import { BalanceChart } from "@/components/charts/BalanceChart";
import { Badge, type Tone } from "@/components/ui/Badge";
import { Panel } from "@/components/ui/Panel";
import { Loaded, Notice } from "@/components/ui/Status";
import { money, time } from "@/lib/format";
import "./position.css";

export function PositionPage() {
  const query = usePosition();
  return (
    <Loaded query={query}>
      {({ accounts, now }) => (
        <div className="stack">
          <h1>Cash position at {time(now)}</h1>
          {accounts.map((a) => <Account key={a.id} account={a} now={now} />)}
        </div>
      )}
    </Loaded>
  );
}

function Account({ account: a, now }: { account: AccountView; now: string }) {
  return (
    <Panel>
      <div className="row between">
        <div>
          <h2>{a.name}</h2>
          <p className="small soft">{a.bank}, {a.code}</p>
        </div>
        <div className="balance"><span className="small soft">Confirmed balance</span><strong>{money(a.balance, a.currency)}</strong></div>
      </div>
      {!a.feed_ok && <Notice tone="red">The bank feed is silent. This balance may be out of date.</Notice>}
      {a.held_debits > 0 && <Notice tone="amber">Cash may be too high by {money(a.held_debits, a.currency)}. Held debits are not in this balance. See Bank feeds.</Notice>}
      {a.later_debits > 0 && <Notice tone="blue">Debits of {money(a.later_debits, a.currency)} are dated tomorrow or later. They are not in today's balance.</Notice>}
      {a.earlier_debits > 0 && <Notice tone="blue">Debits of {money(a.earlier_debits, a.currency)} from an earlier day are held. They may already be in the opening balance.</Notice>}
      <div className="position-split">
        <BalanceChart account={a} now={now} />
        <div className="scroll-x">
          <table>
            <thead><tr><th>Due</th><th>Money</th><th className="number">Amount</th><th>State</th></tr></thead>
            <tbody>{a.flows.map((f) => <Row key={f.id} flow={f} currency={a.currency} />)}</tbody>
          </table>
        </div>
      </div>
      {a.forecast && <p className="small soft">The plan includes normal unscheduled cash, forecast with {a.forecast.model} at {time(a.forecast.made_at)}.</p>}
    </Panel>
  );
}

function state(f: Flow): [string, Tone] {
  if (f.status === "settled") return [`${f.direction === "in" ? "Arrived" : "Paid"} ${time(f.settled_at)}`, "green"];
  if (f.status === "failed") return ["Failed", "red"];
  if (f.status === "cancelled") return ["Cancelled", "grey"];
  if (f.late) return [f.settled > 0 ? "Short" : "Late", "red"];
  return [f.hard_deadline ? "Fixed deadline" : "Waiting", f.hard_deadline ? "amber" : "grey"];
}

function Row({ flow: f, currency }: { flow: Flow; currency: string }) {
  const [words, tone] = state(f);
  return (
    <tr>
      <td>{time(f.due_at)}</td>
      <td>{f.direction === "in" ? "From" : "To"} {f.party}<div className="small soft">{f.kind === "funding" ? "Funding" : f.kind}, {f.reference}</div></td>
      <td className="number">{f.direction === "in" ? "+" : "−"}{money(f.amount, currency)}</td>
      <td><Badge tone={tone}>{words}</Badge></td>
    </tr>
  );
}
