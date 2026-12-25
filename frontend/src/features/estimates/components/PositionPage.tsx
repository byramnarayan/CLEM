/**
 * File:    src/features/estimates/components/PositionPage.tsx
 * Feature: estimates
 * Moved:   from src/features/position/PositionPage.tsx. Only the imports changed.
 */
"use client";

import Link from "next/link";
import { usePosition } from "@/api/position/hooks";
import type { AccountView, Flow } from "@/api/position/types";
import { BalanceChart } from "@/components/charts/BalanceChart";
import { Badge, type Tone } from "@/components/ui/Badge";
import { historyWords, OriginBadge } from "@/components/ui/DataOrigin";
import { Panel } from "@/components/ui/Panel";
import { Loaded, Notice } from "@/components/ui/Status";
import { date, exactMoney, money, time } from "@/lib/format";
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
          <p className="small soft">{a.bank}, {a.code}{a.calendar && `. Business day: ${a.calendar}`}</p>
        </div>
        <OriginBadge origin={a.origin} />
      </div>
      <Figures account={a} />
      {a.statement?.state === "failed" && !a.statement.answered_by && (
        <Notice tone="red">Statement {a.statement.number} does not agree. {a.statement.reason} <Link href="/feeds?tab=statements">Open the statement check</Link></Notice>
      )}
      {a.missing_rows.total > 0 && (
        <Notice tone="amber"><strong>Data incomplete ({a.missing_rows.total}).</strong> {a.missing_rows.movements > 0 ? "Bank movements wait in quarantine, so money may have moved that is not in this balance." : "Planned rows wait in quarantine, so a payment or a receipt may be missing here."} <Link href={`/feeds?tab=quarantine&account=${a.code}`}>Open the quarantine</Link></Notice>
      )}
      {a.opening_is_old && a.opening_date && <Notice tone="amber">The opening balance is of {date(a.opening_date)}. Later days are not in it. Load the opening balance of today.</Notice>}
      {!a.feed_ok && <Notice tone="red">The bank feed is silent. This balance may be out of date.</Notice>}
      {a.held_debits > 0 && <Notice tone="amber">Cash may be too high by {money(a.held_debits, a.currency)}. Held debits are not in this balance. <Link href={`/feeds?tab=entries&state=held&direction=out&account=${a.code}`}>See them</Link></Notice>}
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
      {a.forecast && <p className="small soft">The plan includes normal unscheduled cash, forecast with {a.forecast.model} at {time(a.forecast.made_at)}, from {historyWords(a.forecast.history, a.forecast.history_days, "day")}.{a.forecast.only_out && " Only money that leaves is planned, because money that nobody expected must be checked on this account."}</p>}
    </Panel>
  );
}

/** Three figures that are never mixed. Decisions use only the usable cash. */
function Figures({ account: a }: { account: AccountView }) {
  const { bank_balance: bank, usable, under_review: review, held_debits: debits, committed } = a.figures;
  return (
    <>
      <dl className="figures">
        <div><dt>Bank balance</dt><dd>{money(bank, a.currency)}</dd></div>
        <div className="figure-main"><dt>Usable cash</dt><dd>{money(usable, a.currency)}</dd></div>
        <div><dt>Committed funding</dt><dd>{money(committed, a.currency)}</dd></div>
      </dl>
      <details className="small soft">
        <summary>How is this calculated?</summary>
        <p>
          Bank balance {exactMoney(bank, a.currency)} = usable cash {exactMoney(usable, a.currency)} +{" "}
          <Link href={`/feeds?tab=entries&state=under_review&account=${a.code}`}>under review {exactMoney(review, a.currency)}</Link>{" "}
          − held debits {exactMoney(debits, a.currency)}.
        </p>
        <p>CLEM decides with the usable cash. Committed funding is approved but not confirmed by the bank, so it is in neither of the other two.</p>
      </details>
    </>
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
