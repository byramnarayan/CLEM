/**
 * File:    src/features/facts/components/entries/EntriesTab.tsx
 * Feature: facts
 * Purpose: Every bank entry, with search and filters.
 */
import { useEffect, useRef, useState } from "react";
import { useEntries } from "@/api/feeds/hooks";
import { usePosition } from "@/api/position/hooks";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Empty, Loaded, Problem } from "@/components/ui/Status";
import { dateTime, money } from "@/lib/format";
import { type Filters, isFiltered, NO_FILTERS, readFilters, SORTS, STATES, toQuery } from "../../services/filters";
import { useAddress } from "../../services/useAddress";
import { entryWords } from "../../services/words";
import { EntryPanel } from "./EntryPanel";
import "./entries.css";

const QUICK = ["needs_answer", "held", "reversed", "copies"];

export function EntriesTab() {
  const { params, set } = useAddress();
  const filters = readFilters(params);
  const query = useEntries(toQuery(filters));
  const accounts = usePosition().data?.accounts ?? [];
  const open = Number(params.get("entry"));
  const change = (changes: Partial<Filters>) => set({ page: "", ...changes });
  const clear = () => change({ ...NO_FILTERS, state: "", sort: "", page: "" });
  return (
    <div className="stack">
      <div className="row entry-filters">
        <Typed label="Search" hint="Reference or bank" value={filters.search} onType={(search) => change({ search })} />
        <label>Account
          <select value={filters.account} onChange={(e) => change({ account: e.target.value })}>
            <option value="">All accounts</option>
            {accounts.map((a) => <option key={a.id} value={a.code}>{a.name}</option>)}
          </select>
        </label>
        <label>State
          <select value={filters.state} onChange={(e) => change({ state: e.target.value })}>
            {STATES.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
        </label>
        <label>Direction
          <select value={filters.direction} onChange={(e) => change({ direction: e.target.value })}>
            <option value="">In and out</option><option value="in">Money in</option><option value="out">Money out</option>
          </select>
        </label>
        <Typed label="From amount" value={filters.min_amount} onType={(min_amount) => change({ min_amount })} number />
        <Typed label="To amount" value={filters.max_amount} onType={(max_amount) => change({ max_amount })} number />
        <label>Order
          <select value={filters.sort} onChange={(e) => change({ sort: e.target.value })}>
            {SORTS.map(([id, name]) => <option key={id} value={id}>{name}</option>)}
          </select>
        </label>
      </div>
      <div className="row">
        {STATES.filter(([id]) => QUICK.includes(id)).map(([id, name]) => (
          <Button key={id} aria-pressed={filters.state === id} onClick={() => change({ state: filters.state === id ? "" : id })}>{name}</Button>
        ))}
        {isFiltered(filters) && <Button kind="link" onClick={clear}>Clear filters</Button>}
      </div>
      {query.data && <Problem error={query.error} />}
      <Loaded query={query}>
        {({ entries, total, page, page_size: size }) => total === 0 ? (
          <Empty>
            {isFiltered(filters) ? <>No entry fits these filters. <Button kind="link" onClick={clear}>Clear filters</Button></>
              : "No bank entry has arrived yet. They come from the bank feeds, or from a file that you load."}
          </Empty>
        ) : (
          <>
            <div className="scroll-x" aria-busy={query.isPlaceholderData}>
              <table>
                <thead><tr><th>Time</th><th>Account</th><th>Bank</th><th>Direction</th><th className="number">Amount</th><th>Reference</th><th>State</th><th>Reason</th></tr></thead>
                <tbody>
                  {entries.map((e) => {
                    const [word, tone] = entryWords(e);
                    return (
                      <tr key={e.id}>
                        <td>{dateTime(e.time)}</td>
                        <td>{e.account}</td>
                        <td>{e.bank ?? "Not given"}</td>
                        <td>{e.direction === "in" ? "In" : "Out"}</td>
                        <td className="number">{e.direction === "in" ? "+" : "−"}{money(e.amount, e.currency)}</td>
                        <td><Button kind="link" className="button button-link entry-link" onClick={() => set({ entry: String(e.id) })}>{e.reference}</Button></td>
                        <td><Badge tone={tone}>{word}</Badge></td>
                        <td className="small">{e.why ?? (e.is_reversal ? "The bank cancelled an earlier entry" : e.matches.map((m) => m.rule).join(", "))}{e.excess > 0 && <div>{money(e.excess, e.currency)} too much, held</div>}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <div className="row between">
              <span className="small soft">{entries.length ? `${(page - 1) * size + 1} to ${(page - 1) * size + entries.length} of ${total}` : `This page is empty. There are ${total} entries.`}</span>
              <div className="row">
                <Button disabled={page <= 1} onClick={() => set({ page: String(Math.min(page - 1, Math.ceil(total / size))) })}>Previous</Button>
                <Button disabled={page * size >= total} onClick={() => set({ page: String(page + 1) })}>Next</Button>
              </div>
            </div>
          </>
        )}
      </Loaded>
      {open > 0 && <EntryPanel id={open} onOpen={(id) => set({ entry: String(id) })} onClose={() => set({ entry: "" })} />}
    </div>
  );
}

/** Waits 300 ms after the last key, so each letter is not a new question to the server. */
function Typed({ label, hint, value, onType, number }: { label: string; hint?: string; value: string; onType: (text: string) => void; number?: boolean }) {
  const [text, setText] = useState(value);
  const sent = useRef(value);
  const send = useRef(onType);
  send.current = onType;
  useEffect(() => { // "Clear filters" or a link changed the value from outside
    if (value !== sent.current) {
      sent.current = value;
      setText(value);
    }
  }, [value]);
  useEffect(() => {
    if (text === sent.current) return;
    const wait = setTimeout(() => { sent.current = text; send.current(text); }, 300);
    return () => clearTimeout(wait);
  }, [text]);
  return <label>{label}<input type={number ? "number" : "text"} min={0} step="any" maxLength={80} placeholder={hint} value={text} onChange={(e) => setText(e.target.value)} /></label>;
}
