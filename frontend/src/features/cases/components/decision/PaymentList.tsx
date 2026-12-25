/**
 * File:    src/features/cases/components/decision/PaymentList.tsx
 * Feature: cases
 * Purpose: Every payment of this case: who decided what, and what the bank confirmed.
 */
import type { CaseDetail, CasePayment } from "@/api/cases/types";
import { Badge, type Tone } from "@/components/ui/Badge";
import { Panel } from "@/components/ui/Panel";
import { money, time } from "@/lib/format";

const RESULT: Record<CasePayment["result"], [string, Tone]> = {
  waiting: ["Not known yet", "grey"], settled: ["Paid", "green"], failed: ["Missed its deadline", "red"],
  safe: ["No longer at risk", "green"],
};
const STATUS: Record<string, string> = {
  pending: "waiting for approval", rejected: "rejected", stale: "out of date", failed: "the funding did not arrive",
  replaced: "replaced",
};
const FUNDING = { not_confirmed: "Funding not confirmed", waiting: "Funding on its way", arrived: "Funding arrived" };

export function PaymentList({ data: c }: { data: CaseDetail }) {
  if (c.payments.length === 0) return null;
  return (
    <Panel title="Payments in this case">
      <div className="scroll-x">
        <table>
          <thead><tr><th>Payment</th><th>Amount</th><th>Decision</th><th>Proposed by</th><th>Approved by</th><th>Result</th></tr></thead>
          <tbody>{c.payments.map((p) => <Row key={p.id} payment={p} currency={c.currency} />)}</tbody>
        </table>
      </div>
    </Panel>
  );
}

function Row({ payment: p, currency }: { payment: CasePayment; currency: string }) {
  const [words, tone] = RESULT[p.result];
  return (
    <tr>
      <td><strong>{p.reference}</strong>{p.due_at && <div className="small soft">Due {time(p.due_at)}</div>}</td>
      <td>{money(p.amount, currency)}</td>
      <td>
        {p.decision ?? "No decision yet"}{p.status && STATUS[p.status] && `, ${STATUS[p.status]}`}
        {p.funding && <div className="small soft">{FUNDING[p.funding]}</div>}
      </td>
      <td>{p.proposed_by}</td>
      <td>{p.approved_by}</td>
      <td><Badge tone={tone}>{words}</Badge></td>
    </tr>
  );
}
