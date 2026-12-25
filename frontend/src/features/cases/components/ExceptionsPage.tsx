/**
 * File:    src/features/cases/components/ExceptionsPage.tsx
 * Feature: cases
 * Moved:   from src/features/exceptions/ExceptionsPage.tsx. Only the imports changed.
 */
"use client";

import Link from "next/link";
import { useCases } from "@/api/cases/hooks";
import type { CaseRow } from "@/api/cases/types";
import { useMe } from "@/auth/AuthContext";
import { DayPicker, useDay } from "@/components/days/DayPicker";
import { Badge } from "@/components/ui/Badge";
import { Panel } from "@/components/ui/Panel";
import { Empty, Loaded } from "@/components/ui/Status";
import { ADVICE_TONE, STEP_NAMES } from "@/components/ui/words";
import { date, minutesBetween, time, timeLeft } from "@/lib/format";
import { Ranking } from "../../decision/components/planner/Ranking";
import "./exceptions.css";

export function ExceptionsPage() {
  const day = useDay();
  const { live } = useMe();
  const query = useCases(day);
  return (
    <Loaded query={query}>
      {({ cases, now }) => {
        const open = cases.filter((c) => c.step !== "closed");
        const closed = cases.filter((c) => c.step === "closed");
        return (
          <div className="stack">
            <Today open={open} closed={closed.length} day={day} />
            <DayPicker />
            {!day && <Ranking />}
            <Panel title={day ? "Open on that day, and still open now" : "Open cases"}>
              {open.length ? <CaseTable cases={open} now={now} /> : (
                <Empty>{day ? "Every case of that day is closed." : `Every expected receipt is on time so far.${live ? "" : ' Open "Demo controls" and jump to 13:15 to see the first problem.'}`}</Empty>
              )}
            </Panel>
            {closed.length > 0 && <Panel title={day ? "Closed since then" : "Closed today"}><CaseTable cases={closed} now={now} /></Panel>}
          </div>
        );
      }}
    </Loaded>
  );
}

function Today({ open, closed, day }: { open: CaseRow[]; closed: number; day: string }) {
  const critical = open.filter((c) => c.critical).length;
  return (
    <header className="today deep corners">
      <h1>{day ? `The cases of ${date(day)}, as they are now` : headline(open)}</h1>
      <div className="today-count">
        <span className={critical ? "today-critical" : undefined}><strong>{critical}</strong>Critical</span>
        <span><strong>{open.length}</strong>Open</span>
        <span><strong>{closed}</strong>{day ? "Closed" : "Closed today"}</span>
      </div>
    </header>
  );
}

function headline(open: CaseRow[]): string {
  const critical = open.filter((c) => c.critical).length;
  if (!open.length) return "No open cases";
  if (!critical) return `${open.length} open, none critical`;
  return `${critical} critical ${critical === 1 ? "case needs" : "cases need"} attention first`;
}

function CaseTable({ cases, now }: { cases: CaseRow[]; now: string }) {
  const me = useMe();
  return (
    <div className="scroll-x">
      <table className="cases">
        <thead><tr><th>Case</th><th>What CLEM says</th><th>Clock</th><th>Owner</th><th>Step</th></tr></thead>
        <tbody>
          {cases.map((c) => (
            <tr key={c.id} className={c.critical && c.step !== "closed" ? "case-critical" : ""}>
              <td>
                <Link href={`/cases/${c.id}`} className="case-link">{c.title}</Link>
                <div className="row small soft">
                  {c.critical && <Badge tone="red">Critical</Badge>}
                  <span>{c.type_name}{c.account && `, ${c.account}`}</span>
                </div>
              </td>
              <td>{c.headline && c.advice ? <Badge tone={ADVICE_TONE[c.advice]}>{c.headline}</Badge> : <span className="soft">A person must check</span>}</td>
              <td><Clock row={c} now={now} /></td>
              <td>{c.owner.id === me.id ? <strong>You</strong> : c.owner.name}{c.escalated && <div><Badge tone="amber">Taken over</Badge></div>}</td>
              <td>{STEP_NAMES[c.step]}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Clock({ row, now }: { row: CaseRow; now: string }) {
  if (row.step === "closed") return <>Closed {time(row.closed_at)}</>;
  if (row.step === "accepting") return <>Result is confirmed</>;
  if (!row.clock_ends_at) return null;
  const soon = minutesBetween(now, row.clock_ends_at) <= 10;
  return (
    <>
      <strong>{row.clock_label} {time(row.clock_ends_at)}</strong>
      <div className={`small ${soon ? "soon" : "soft"}`}>{timeLeft(now, row.clock_ends_at)}</div>
    </>
  );
}
