/**
 * File:    src/features/value/components/HeldPayments.tsx
 * Feature: value
 * Moved:   from src/features/value/HeldPayments.tsx. Only the imports changed.
 */
import Link from "next/link";
import type { ValueView } from "@/api/value/types";
import { Panel } from "@/components/ui/Panel";
import { money } from "@/lib/format";

const DECISIONS: Record<string, string> = { hold: "Held for checking", release: "Released" };

export function HeldPayments({ rows }: { rows: ValueView["holds"] }) {
  return (
    <Panel title="Payments with a wrong amount">
      <p className="small soft">These are shown but never added to cost avoided, because nobody knows whether the bank would have stopped them.</p>
      <table>
        <thead><tr><th>Case</th><th className="number">Payment says</th><th className="number">Plan says</th><th>Decision</th></tr></thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id}>
              <td><Link href={`/cases/${r.id}`}>{r.title}</Link></td>
              <td className="number">{r.actual === null ? "" : money(r.actual, r.currency)}</td>
              <td className="number">{r.scheduled === null ? "Not planned" : money(r.scheduled, r.currency)}</td>
              <td>{r.decision ? DECISIONS[r.decision] ?? r.decision : "Waiting"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </Panel>
  );
}
