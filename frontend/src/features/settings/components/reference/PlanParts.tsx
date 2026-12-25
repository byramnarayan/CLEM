/**
 * File:    src/features/settings/components/reference/PlanParts.tsx
 * Feature: settings
 * Purpose: The holidays of each calendar, and the payouts that repeat.
 */
import { useSend } from "@/api/core/useSend";
import { settingsApi } from "@/api/settings/requests";
import type { CalendarView, ReferenceRow, ReferenceView } from "@/api/settings/types";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Empty, Notice, Problem } from "@/components/ui/Status";
import { date, exactMoney } from "@/lib/format";
import { calendarWords, repeatWords, STATUS } from "../../services/reference";

export function Holidays({ calendars }: { calendars: CalendarView[] }) {
  return (
    <section className="stack">
      <h2>Business days and holidays</h2>
      {calendars.map((c) => (
        <div key={c.code}>
          <strong>{c.code}</strong> <span className="small soft">{calendarWords(c)}</span>
          {c.years_missing.length > 0 && <Notice tone="amber">No holidays are loaded for {c.years_missing.join(" and ")}. A senior can load them under Bank feeds.</Notice>}
          {c.holidays.length > 0 && (
            <details>
              <summary>Holidays ({c.holidays.length})</summary>
              <ul>{c.holidays.map((h) => <li key={h.date}>{date(h.date)}: {h.name}{h.closes_early && `, closes at ${h.closes_early}`}{!h.counts && <span className="soft"> (loaded too late to move this day)</span>}</li>)}</ul>
            </details>
          )}
        </div>
      ))}
    </section>
  );
}

export function Payouts({ data, onChange }: { data: ReferenceView; onChange?: (row: ReferenceRow) => void }) {
  const send = useSend();
  return (
    <section className="stack">
      <h2>Repeating payouts</h2>
      <p className="small soft">CLEM adds each payment to the plan when its day begins. A new or changed payout works from the next business day. To stop one, give it a last day.</p>
      {data.payouts.length === 0 ? <Empty>There are no repeating payouts yet.</Empty> : (
        <div className="scroll-x">
          <table>
            <thead><tr><th>Payout</th><th className="number">Amount</th><th>When</th><th>State</th>{onChange && <th><span className="hidden">Change</span></th>}</tr></thead>
            <tbody>
              {data.payouts.map((row) => {
                const p = row.record, [words, tone] = STATUS[row.status], past = row.past ?? [];
                return (
                  <tr key={row.key}>
                    <td><strong>{p.name}</strong><div className="small soft">{p.direction === "in" ? "From" : "To"} {p.bank}, {p.account}</div></td>
                    <td className="number">{p.direction === "in" ? "+" : "−"}{exactMoney(Number(p.amount))}</td>
                    <td>{repeatWords(p)}
                      {past.length > 0 && (
                        <div className="small">In {past.length} past {past.length === 1 ? "day" : "days"} this payout looks like unplanned cash ({past.map((x) => date(x.day)).slice(0, 3).join(", ")}{past.length > 3 && ", …"}). It is planned now, so the forecast should leave it out.{" "}
                          {data.may_load && row.id !== undefined && <Button kind="link" disabled={send.isPending} onClick={() => send.mutate(() => settingsApi.cleanPast(row.id!, past.map((x) => x.day)))}>Leave it out</Button>}</div>
                      )}
                      {!!row.cleaned && <div className="small soft">Left out of {row.cleaned} past days by {row.cleaned_by}</div>}</td>
                    <td><Badge tone={tone}>{words}</Badge></td>
                    {onChange && <td>{row.status === "approved" && <Button onClick={() => onChange(row)}>Change</Button>}</td>}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <Problem error={send.error} />
    </section>
  );
}
