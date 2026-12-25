/**
 * File:    src/features/decision/components/planner/PlanPage.tsx
 * Feature: decision
 * Purpose: One plan for one account: the late money, every payment in time order, and the balance through the day.
 */
"use client";

import Link from "next/link";
import { useState } from "react";
import { usePlan } from "@/api/plans/hooks";
import type { PlanPayment, PlanView } from "@/api/plans/types";
import { TimelineChart } from "@/components/charts/TimelineChart";
import { Badge } from "@/components/ui/Badge";
import { historyWords } from "@/components/ui/DataOrigin";
import { Panel } from "@/components/ui/Panel";
import { Loaded, Notice, Problem } from "@/components/ui/Status";
import { ADVICE_TONE } from "@/components/ui/words";
import { exactMoney, money, percent, time } from "@/lib/format";
import { whatBreaksIt } from "../../services/ranking";
import { PartList } from "../plan/PartList";
import { CompareTable } from "./CompareTable";
import { type Choice, LateMoney } from "./LateMoney";
import "./planner.css";

export function PlanPage({ account }: { account: number }) {
  const [choices, setChoices] = useState<Record<string, Choice>>({});
  const pick = (wanted: Choice) => Object.keys(choices).filter((name) => choices[name] === wanted).sort();
  const query = usePlan(account, { arrives: pick("arrives"), missing: pick("missing") });
  return (
    <div className="stack">
      <Link href="/" className="small">Back to all cases</Link>
      {query.data && <Problem error={query.error} />}
      <Loaded query={query}>
        {(plan) => (
          <>
            <Header plan={plan} />
            <LateMoney plan={plan} choices={choices} onChoose={(name, choice) => setChoices({ ...choices, [name]: choice })} onClear={() => setChoices({})} />
            <Panel title="Payments, the first deadline first">
              {plan.payments.length === 0 ? <p className="soft">No payment is left today.</p> : (
                <ol className="plan-payments">{plan.payments.map((p) => <Payment key={p.id} payment={p} currency={plan.currency} />)}</ol>
              )}
            </Panel>
            <Panel title="The balance through the day"><TimelineChart points={plan.timeline.points} currency={plan.currency} /></Panel>
            {!plan.trial && <CompareTable account={account} on={plan.on} />}
          </>
        )}
      </Loaded>
    </div>
  );
}

function Header({ plan }: { plan: PlanView }) {
  return (
    <>
      <header className="today deep corners">
        <div className="stack">
          <span className="small soft">{plan.account}, at {time(plan.now)}{plan.version !== null && `, plan ${plan.version}`}</span>
          <h1>{plan.headline}</h1>
        </div>
        <div className="plan-figures">
          <span><strong>{money(plan.usable, plan.currency)}</strong>Usable cash</span>
          <span><strong>{money(plan.committed, plan.currency)}</strong>Committed funding</span>
        </div>
      </header>
      {plan.trial && <Notice tone="blue"><strong>This is a trial.</strong> Nothing is saved, and the cases do not change.</Notice>}
      {!plan.on && <Notice tone="amber"><strong>Preview.</strong> The cards of the cases still decide. Two people can turn on &quot;One plan for each account decides&quot; in Settings.</Notice>}
      {plan.cases.length > 0 && (
        <p>{plan.on ? "Propose and approve on one of these cases. One decision covers them all: " : "Open cases on this account: "}
          {plan.cases.map((c, i) => <span key={c.id}>{i > 0 && ", "}<Link href={`/cases/${c.id}`}>{c.title}</Link></span>)}.</p>
      )}
    </>
  );
}

function Payment({ payment: p, currency }: { payment: PlanPayment; currency: string }) {
  const options = p.options.filter((o) => o.id !== "wait");
  return (
    <li>
      <div className="row between">
        <strong>{time(p.due_at)}: {money(p.amount, currency)} to {p.party}</strong>
        {p.at_risk ? <Badge tone={ADVICE_TONE[p.advice]}>{p.headline}</Badge> : <Badge tone="green">Enough cash</Badge>}
      </div>
      <p className="small soft">{p.reference}. {p.hard_deadline ? "This deadline is fixed." : "This payment can be late for a charge."}</p>
      {p.at_risk && p.shortfall > 0 && (
        <>
          <p>Gap <strong>{exactMoney(p.shortfall, currency)}</strong>. {whatBreaksIt(p.groups)} Careful chance {percent(p.chance_used)}.</p>
          {p.history.length > 0 && <p className="small soft">The chance uses {p.history.map((h) => `${historyWords(h.history, h.history_cases)} for ${h.party}`).join(", and ")}.</p>}
          {p.forecast_history && <p className="small soft">Unplanned cash is forecast from {historyWords(p.forecast_history.source, p.forecast_history.days, "day")}.</p>}
          {options.length > 0 && (
            <div className="scroll-x">
              <table>
                <thead><tr><th>Choice</th><th className="number">Cost</th><th>Decide by</th></tr></thead>
                <tbody>{options.map((o) => (
                  <tr key={o.id} className={o.available ? "" : "option-off"}>
                    <td><strong>{o.label}</strong> {o.available && o.id === options.find((x) => x.available)?.id && <Badge tone="teal">Cheapest</Badge>}
                      {o.parts && <PartList parts={o.parts} currency={currency} />}
                      {o.why_not && <div className="small">Not available. {o.why_not}.</div>}</td>
                    <td className="number">{exactMoney(o.cost_if_needed, currency)}</td>
                    <td>{o.available && o.decide_by ? time(o.decide_by) : ""}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          )}
          {!!p.missing && <Notice tone="red">No source can cover {exactMoney(p.missing, currency)}. Tell the senior now.</Notice>}
        </>
      )}
      {p.notes.map((note) => <Notice key={note} tone="amber">{note}</Notice>)}
    </li>
  );
}
