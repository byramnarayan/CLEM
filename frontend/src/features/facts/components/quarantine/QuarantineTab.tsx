/**
 * File:    src/features/facts/components/quarantine/QuarantineTab.tsx
 * Feature: facts
 * Purpose: The rows that CLEM could not read safely. A person corrects a row, or dismisses it with a reason.
 */
import { type FormEvent, useState } from "react";
import { useSend } from "@/api/core/useSend";
import { useLoadedFiles, useWaitingRows } from "@/api/feeds/hooks";
import { feedsApi } from "@/api/feeds/requests";
import type { WaitingRow } from "@/api/feeds/types";
import { usePosition } from "@/api/position/hooks";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Empty, Loaded, Problem } from "@/components/ui/Status";
import { dateTime } from "@/lib/format";
import { fileWords, KINDS, kindWords, rowCount, stateWords } from "../../services/uploads";
import { useAddress } from "@/lib/useAddress";
import { FixRow } from "./FixRow";

export function QuarantineTab() {
  const { params, set } = useAddress();
  const [search, setSearch] = useState("");
  const [fixing, setFixing] = useState<WaitingRow | null>(null);
  const [dismissing, setDismissing] = useState<number[] | null>(null);
  const [chosen, setChosen] = useState<number[]>([]);
  const filters = { state: params.get("rows") ?? "waiting", account: params.get("account") ?? "", kind: params.get("kind") ?? "", file_id: params.get("file") ?? "" };
  const query = useWaitingRows(new URLSearchParams(Object.entries({ ...filters, state: filters.state === "all" ? "" : filters.state, search })
    .filter(([name, value]) => value || name === "state")).toString());
  const accounts = usePosition().data?.accounts ?? [];
  const files = (useLoadedFiles().data?.files ?? []).filter((f) => f.quarantined);
  const change = (changes: Record<string, string>) => { setChosen([]); set(changes); };
  return (
    <div className="stack">
      <p className="soft">These rows of a file have a mistake, so CLEM did not load them. They never count as cash. Until you answer them, their account says that its data is not complete.</p>
      <div className="row">
        <label>Rows
          <select value={filters.state} onChange={(e) => change({ rows: e.target.value })}>
            <option value="waiting">Waiting</option><option value="corrected">Corrected</option><option value="replaced">Replaced</option>
            <option value="dismissed">Dismissed</option><option value="all">All</option>
          </select>
        </label>
        <label>Account
          <select value={filters.account} onChange={(e) => change({ account: e.target.value })}>
            <option value="">All accounts</option>
            {accounts.map((a) => <option key={a.id} value={a.code}>{a.name}</option>)}
          </select>
        </label>
        <label>What it is
          <select value={filters.kind} onChange={(e) => change({ kind: e.target.value })}>
            <option value="">Everything</option>
            {(["expected_flows", "bank_movements", "past_delays", "past_unplanned"] as const).map((k) => <option key={k} value={k}>{KINDS[k]}</option>)}
          </select>
        </label>
        <label>File
          <select value={filters.file_id} onChange={(e) => change({ file: e.target.value })}>
            <option value="">All files</option>
            {files.map((f) => <option key={f.id} value={f.id}>{f.name} ({f.quarantined})</option>)}
          </select>
        </label>
        <label>Reason or value<input type="text" maxLength={80} value={search} onChange={(e) => { setChosen([]); setSearch(e.target.value); }} /></label>
      </div>
      {query.data && <Problem error={query.error} />}
      <Loaded query={query}>
        {({ rows, total, may_answer: may }) => rows.length === 0 ? (
          <Empty>{filters.state === "waiting" ? "No row waits here. Every row of your files was read." : "No row fits these filters."}</Empty>
        ) : (
          <>
            {may && filters.state === "waiting" && (
              <div className="row">
                <Button onClick={() => setChosen(chosen.length === rows.length ? [] : rows.map((r) => r.id))}>{chosen.length === rows.length ? "Choose none" : "Choose all"}</Button>
                <Button disabled={!chosen.length} onClick={() => setDismissing(chosen)}>Dismiss {rowCount(chosen.length)}</Button>
              </div>
            )}
            <div className="scroll-x" aria-busy={query.isPlaceholderData}>
              <table>
                <thead><tr>{may && <th><span className="hidden">Choose</span></th>}<th>Row</th><th>Account</th><th>What is wrong</th><th>State</th><th><span className="hidden">Answer</span></th></tr></thead>
                <tbody>
                  {rows.map((r) => (
                    <Row key={r.id} row={r} may={may} chosen={chosen.includes(r.id)} onFix={() => setFixing(r)}
                      onChoose={() => setChosen(chosen.includes(r.id) ? chosen.filter((id) => id !== r.id) : [...chosen, r.id])} />
                  ))}
                </tbody>
              </table>
            </div>
            {rows.length < total && <p className="small soft">The first {rows.length} of {total} are shown.</p>}
          </>
        )}
      </Loaded>
      <LoadedFiles />
      {fixing && <FixRow row={fixing} onClose={() => setFixing(null)} />}
      {dismissing && <Dismiss ids={dismissing} onClose={() => setDismissing(null)} onDone={() => { setDismissing(null); setChosen([]); }} />}
    </div>
  );
}

function Row({ row: r, may, chosen, onChoose, onFix }: { row: WaitingRow; may: boolean; chosen: boolean; onChoose: () => void; onFix: () => void }) {
  const [words, tone] = stateWords(r.state);
  return (
    <tr>
      {may && <td>{r.state === "waiting" && <input type="checkbox" checked={chosen} onChange={onChoose} aria-label={`Choose row ${r.line} of ${r.file}`} />}</td>}
      <td><strong>Row {r.line}</strong><div className="small soft">{r.file}, {kindWords(r.kind).toLowerCase()}</div>
        <div className="small soft">{r.values.filter((v) => v.value).slice(0, 3).map((v) => v.value).join(", ")}</div></td>
      <td>{r.accounts.join(", ") || "Not known"}</td>
      <td>{r.problems.map((p) => <div key={p.column + p.fix}><strong>{p.column}</strong>: {p.value || "empty"}<div className="small soft">{p.fix}</div></div>)}</td>
      <td><Badge tone={tone}>{words}</Badge>{r.answered_by && <div className="small soft">{r.answered_by}: {r.reason}</div>}</td>
      <td>{may && r.state === "waiting" && <Button onClick={onFix}>Fix and load</Button>}</td>
    </tr>
  );
}

function Dismiss({ ids, onClose, onDone }: { ids: number[]; onClose: () => void; onDone: () => void }) {
  const [reason, setReason] = useState("");
  const send = useSend(onDone);
  function submit(event: FormEvent) {
    event.preventDefault();
    send.mutate(() => feedsApi.dismissRows(ids, reason));
  }
  return (
    <Dialog title={`Dismiss ${rowCount(ids.length)}`} onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <p>CLEM will not wait for {ids.length === 1 ? "this row" : "these rows"} any more. If it was real money, CLEM will not see it. The {ids.length === 1 ? "row stays" : "rows stay"} in the list with your reason.</p>
        <label>Why?<input type="text" value={reason} onChange={(e) => setReason(e.target.value)} required minLength={3} maxLength={400} /></label>
        <Problem error={send.error} />
        <div><Button type="submit" kind="main" disabled={send.isPending}>{send.isPending ? "Saving…" : "Dismiss"}</Button></div>
      </form>
    </Dialog>
  );
}

/** Who loaded what, and what happened to it. */
function LoadedFiles() {
  const files = useLoadedFiles().data?.files ?? [];
  if (!files.length) return null;
  return (
    <details>
      <summary>Every file that was loaded ({files.length})</summary>
      <div className="scroll-x">
        <table>
          <thead><tr><th>File</th><th>Loaded</th><th className="number">Rows</th><th className="number">Right</th><th className="number">Quarantined</th><th>Fingerprint</th></tr></thead>
          <tbody>
            {files.map((f) => (
              <tr key={f.id}>
                <td><strong>{f.name}</strong><div className="small soft">{fileWords(f)}</div></td>
                <td>{f.loaded_by}<div className="small soft">{dateTime(f.loaded_at)}</div></td>
                <td className="number">{f.rows ?? ""}</td><td className="number">{f.loaded ?? ""}</td><td className="number">{f.quarantined ?? ""}</td>
                <td className="small soft" title={f.fingerprint}>{f.fingerprint.slice(0, 12)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
