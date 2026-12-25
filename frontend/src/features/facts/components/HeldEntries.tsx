/**
 * File:    src/features/facts/components/HeldEntries.tsx
 * Feature: facts
 * Purpose: Bank entries that do not count today, with the reason.
 */
import type { HeldEntry } from "@/api/feeds/types";
import { Panel } from "@/components/ui/Panel";
import { money, time } from "@/lib/format";

export function HeldEntries({ entries }: { entries: HeldEntry[] }) {
  return (
    <Panel title={`Held entries (${entries.length})`}>
      <p className="soft">These are not in any balance and are not matched. To correct a date, load the entry again with the same message number.</p>
      <div className="scroll-x">
        <table>
          <thead><tr><th>Entry</th><th className="number">Amount</th><th>Booked</th><th>Value date</th><th>Why it is held</th></tr></thead>
          <tbody>
            {entries.map((e) => (
              <tr key={e.id}>
                <td><strong>{e.reference}</strong><div className="small soft">{e.account}, from {e.source}</div></td>
                <td className="number">{e.direction === "in" ? "+" : "−"}{money(e.amount, e.currency)}</td>
                <td>{e.booking_date ?? "Not known"}{e.booked_at && ` ${time(e.booked_at)}`}</td>
                <td>{e.value_date ?? "Not given"}</td>
                <td>{e.why}.{e.notes.length > 0 && <div className="small soft">{e.notes.join(", ")}</div>}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Panel>
  );
}
