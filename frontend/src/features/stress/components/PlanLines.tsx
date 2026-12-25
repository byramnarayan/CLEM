/**
 * File:    src/features/stress/components/PlanLines.tsx
 * Feature: stress
 * Purpose: The real plan of today beside the test, so nobody mixes the two.
 */
import Link from "next/link";
import type { PlanLine } from "@/api/stress/types";
import { Panel } from "@/components/ui/Panel";
import { money, time } from "@/lib/format";

export function PlanLines({ rows }: { rows: PlanLine[] }) {
  return (
    <Panel title="The real plan now">
      <div className="scroll-x">
        <table>
          <thead><tr><th>Account</th><th className="number">Usable cash</th><th className="number">Under review</th><th className="number">Committed funding</th><th>First payment at risk</th></tr></thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.account_id}>
                <td><Link href={`/plans/${r.account_id}`}>{r.account}</Link></td>
                <td className="number">{money(r.usable, r.currency)}</td>
                <td className="number">{money(r.under_review, r.currency)}</td>
                <td className="number">{money(r.committed, r.currency)}</td>
                <td>{r.payment ? <>{r.payment.reference} at {time(r.payment.due_at)}, {money(r.payment.shortfall, r.currency)} short. {r.headline}</> : <span className="soft">None</span>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}
