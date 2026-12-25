/**
 * File:    src/features/decision/components/planner/Ranking.tsx
 * Feature: decision
 * Purpose: What matters first. The largest late amount is often not the one that can break a payment.
 */
import Link from "next/link";
import { useState } from "react";
import { usePlans } from "@/api/plans/hooks";
import type { AccountPlan } from "@/api/plans/types";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Problem } from "@/components/ui/Status";
import { ADVICE_TONE } from "@/components/ui/words";
import { money, time } from "@/lib/format";
import { firstRisk, largestLate, lateTotal, type Order, ranked } from "../../services/ranking";

export function Ranking() {
  const { data, error } = usePlans();
  const [order, setOrder] = useState<Order>("risk");
  if (!data) return <Problem error={error} />;
  const plans = ranked(data.plans, order);
  if (plans.length === 0) return null;
  const switcher = (
    <div className="row" role="group" aria-label="Order">
      <Button aria-pressed={order === "risk"} onClick={() => setOrder("risk")}>By risk</Button>
      <Button aria-pressed={order === "amount"} onClick={() => setOrder("amount")}>Largest first</Button>
    </div>
  );
  return (
    <Panel title="What matters first" side={switcher}>
      <div className="scroll-x">
        <table>
          <thead><tr><th>Account</th><th className="number">Late money</th><th>Payment at risk</th><th className="number">Gap</th><th>Decide by</th><th>Plan</th></tr></thead>
          <tbody>{plans.map((p) => <Row key={p.account_id} plan={p} />)}</tbody>
        </table>
      </div>
    </Panel>
  );
}

function Row({ plan: p }: { plan: AccountPlan }) {
  const risk = firstRisk(p);
  return (
    <tr>
      <td><Link href={`/plans/${p.account_id}`} className="case-link">{p.account}</Link></td>
      <td className="number">{money(lateTotal(p), p.currency)}{p.late.length > 1 && <div className="small soft">largest {money(largestLate(p), p.currency)}</div>}</td>
      <td>{risk ? <>{risk.reference}, {money(risk.amount, p.currency)} at {time(risk.due_at)}</> : <span className="soft">None. No payment needs this money today.</span>}</td>
      <td className="number">{risk ? money(risk.shortfall, p.currency) : ""}</td>
      <td>{risk?.decide_by && time(risk.decide_by)}</td>
      <td>{risk && <Badge tone={ADVICE_TONE[risk.advice]}>{risk.headline}</Badge>}</td>
    </tr>
  );
}
