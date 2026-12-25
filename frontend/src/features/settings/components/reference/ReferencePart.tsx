/**
 * File:    src/features/settings/components/reference/ReferencePart.tsx
 * Feature: settings
 * Purpose: Your accounts, banks and other names: what CLEM uses, what waits for a senior, and every earlier version.
 */
import Link from "next/link";
import { useState } from "react";
import { useReference } from "@/api/settings/hooks";
import type { ReferenceKind, ReferenceRow, ReferenceView } from "@/api/settings/types";
import { useMe } from "@/auth/AuthContext";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { historyWords } from "@/components/ui/DataOrigin";
import { Empty, Loaded } from "@/components/ui/Status";
import { date, exactMoney } from "@/lib/format";
import { STATUS } from "../../services/reference";
import { AddRecord } from "./AddRecord";
import { History } from "./History";
import { Holidays, Payouts } from "./PlanParts";
import { WaitingChanges } from "./WaitingChanges";

export function ReferencePart() {
  const query = useReference();
  const { live } = useMe();
  const [form, setForm] = useState<{ kind: ReferenceKind; row?: ReferenceRow } | null>(null);
  return (
    <Loaded query={query}>
      {(data) => (
        <div className="stack">
          <p className="soft">One person adds an account, a bank, another name or a payout. CLEM does not use it before a senior, who is not that person, approves it.{!live && " The demo bank stays, marked as made-up."}</p>
          <WaitingChanges changes={data.changes.filter((c) => c.status === "pending")} mayApprove={data.may_approve} />
          {data.may_load && (
            <div className="row">
              {(["banks", "aliases", "accounts", "payouts"] as const).map((kind) => <Button key={kind} onClick={() => setForm({ kind })}>{{ banks: "Add a bank", aliases: "Add another name", accounts: "Add an account", payouts: "Add a repeating payout" }[kind]}</Button>)}
              <Link className="button button-plain" href="/feeds?tab=load">Load a file</Link>
            </div>
          )}
          <Accounts data={data} onChange={data.may_load ? (row) => setForm({ kind: "accounts", row }) : undefined} />
          <Banks data={data} onChange={data.may_load ? (row) => setForm({ kind: "banks", row }) : undefined} />
          <Payouts data={data} onChange={data.may_load ? (row) => setForm({ kind: "payouts", row }) : undefined} />
          <Holidays calendars={data.calendars} />
          <History changes={data.changes.filter((c) => c.status !== "pending")} />
          {form && <AddRecord key={form.kind + form.row?.key} kind={form.kind} row={form.row} data={data} onClose={() => setForm(null)} />}
        </div>
      )}
    </Loaded>
  );
}

function State({ row }: { row: ReferenceRow }) {
  const [words, tone] = STATUS[row.status];
  return <><Badge tone={tone}>{words}</Badge>{row.source === "made-up" && <> <Badge tone="grey">Made-up</Badge></>}</>;
}

interface ListProps { data: ReferenceView; onChange?: (row: ReferenceRow) => void }

function Accounts({ data, onChange }: ListProps) {
  return (
    <section>
      <h2>Accounts</h2>
      <div className="scroll-x">
        <table>
          <thead><tr><th>Account</th><th>Bank</th><th className="number">Opening balance</th><th className="number">Minimum</th><th>Use</th><th>State</th>{onChange && <th><span className="hidden">Change</span></th>}</tr></thead>
          <tbody>
            {data.accounts.map((row) => {
              const { name, code, bank, opening_balance: opening, opening_balance_date: day, minimum_balance: least, permitted_use: use, calendar } = row.record;
              return (
                <tr key={row.key}>
                  <td><strong>{name}</strong><div className="small soft">{code}{calendar && `, business day ${calendar}`}</div></td>
                  <td>{bank}</td>
                  <td className="number">{exactMoney(Number(opening))}<div className="small soft">{day && date(String(day))}</div></td>
                  <td className="number">{exactMoney(Number(least))}</td>
                  <td>{use}</td>
                  <td><State row={row} /></td>
                  {onChange && <td>{row.status === "approved" && <Button onClick={() => onChange(row)}>Change</Button>}</td>}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}

function Banks({ data, onChange }: ListProps) {
  if (!data.banks.length) return <Empty>No bank is known yet.</Empty>;
  const waiting = (bank: string) => data.aliases.filter((a) => a.status === "not approved" && a.record.bank === bank).map((a) => String(a.record.alias));
  return (
    <section>
      <h2>Banks</h2>
      <div className="scroll-x">
        <table>
          <thead><tr><th>Bank</th><th>Other names</th><th>Late after</th><th>Past receipts</th><th>State</th>{onChange && <th><span className="hidden">Change</span></th>}</tr></thead>
          <tbody>
            {data.banks.map((row) => (
              <tr key={row.key}>
                <td><strong>{row.record.name}</strong><div className="small soft">{row.record.group}, clears through {row.record.agent}{row.record.bic && `, ${row.record.bic}`}</div></td>
                <td>{row.aliases?.join(", ")}{waiting(String(row.record.name)).map((a) => <div key={a} className="small soft">{a} (not approved)</div>)}</td>
                <td>{row.record.tolerance_minutes} min</td>
                <td>{row.history ? historyWords(row.history, row.cases ?? 0) : "none"}</td>
                <td><State row={row} /></td>
                {onChange && <td>{row.status === "approved" && <Button onClick={() => onChange(row)}>Change</Button>}</td>}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </section>
  );
}
