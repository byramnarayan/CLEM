/**
 * File:    src/features/facts/components/entries/EntryPanel.tsx
 * Feature: facts
 * Purpose: Everything about one entry: dates, versions, links, history and the message of the bank. A held entry can be answered.
 */
import { type FormEvent, useState } from "react";
import { useSend } from "@/api/core/useSend";
import { useEntry } from "@/api/feeds/hooks";
import { feedsApi } from "@/api/feeds/requests";
import type { EntryChoice, EntryDetail, EntryRow } from "@/api/feeds/types";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Loaded, Notice, Problem } from "@/components/ui/Status";
import { dateTime, exactMoney } from "@/lib/format";
import { MatchAnswer } from "../../../cases/components/review/MatchAnswer";
import { change, entryWords, matchWords } from "../../services/words";

const signed = (e: EntryRow) => `${e.direction === "in" ? "+" : "−"}${exactMoney(e.amount, e.currency)}`;

export function EntryPanel({ id, onOpen, onClose }: { id: number; onOpen: (id: number) => void; onClose: () => void }) {
  const query = useEntry(id);
  return (
    <Dialog side title={query.data ? `Entry ${query.data.reference}` : "Entry"} onClose={onClose}>
      <Loaded query={query}>{(entry) => <Detail key={entry.id} entry={entry} onOpen={onOpen} />}</Loaded>
    </Dialog>
  );
}

function Detail({ entry: e, onOpen }: { entry: EntryDetail; onOpen: (id: number) => void }) {
  const [word, tone] = entryWords(e);
  const facts: [string, string | null][] = [
    ["Account", `${e.account} (${e.account_code})`], ["Bank", e.bank], ["Booking date", e.booking_date],
    ["Booked at", e.booked_at && dateTime(e.booked_at)], ["Value date", e.value_date], ["CLEM received it", dateTime(e.received_at)],
    ["Counted on", e.counted_on], ["Status of the bank", e.bank_status], ["Number of the bank", e.servicer_ref], ["UETR", e.uetr],
    ["Message", `${e.message_id}, from ${e.source}`], ["Notes", e.notes.join(", ")],
  ];
  const linked: [string, EntryRow[]][] = [["It cancels", e.reverses ? [e.reverses] : []], ["Cancelled by", e.reversed_by], ["Other versions", e.versions]];
  return (
    <div className="stack">
      <div className="row between"><strong className="entry-amount">{signed(e)}</strong><Badge tone={tone}>{word}</Badge></div>
      {e.why && <Notice tone="amber">{e.why}.</Notice>}
      {e.excess > 0 && <Notice tone="amber">{exactMoney(e.excess, e.currency)} is more than was planned. It cannot be used until a person decides in the case.</Notice>}
      <AnswerForm entry={e} />
      <Matches entry={e} />
      <table><tbody>{facts.map(([name, text]) => <tr key={name}><th>{name}</th><td>{text || <span className="soft">Not given</span>}</td></tr>)}</tbody></table>
      {linked.filter(([, rows]) => rows.length > 0).map(([title, rows]) => (
        <section key={title}>
          <h3>{title}</h3>
          <ul className="entry-list">{rows.map((r) => (
            <li key={r.id}><Button kind="link" className="button button-link entry-link" onClick={() => onOpen(r.id)}>{r.reference}</Button> {signed(r)}, {entryWords(r)[0].toLowerCase()}, {dateTime(r.time)}</li>
          ))}</ul>
        </section>
      ))}
      {e.copies.length > 0 && (
        <section>
          <h3>Also came in</h3>
          <ul className="entry-list">{e.copies.map((c) => <li key={`${c.source} ${c.message_id}`}>{c.message_id}, from {c.source}, {dateTime(c.learned_at)}. Not counted again.</li>)}</ul>
        </section>
      )}
      {e.history.length > 0 && (
        <section>
          <h3>History</h3>
          <ul className="entry-list">{e.history.map((h, i) => <li key={i}><span className="small soft">{dateTime(h.at)}, {h.by}</span><br />{h.reason}</li>)}</ul>
        </section>
      )}
      <details><summary>Original message</summary><pre className="entry-raw">{e.raw || "Not saved."}</pre>{e.raw_is_cut && <p className="small soft">The message is long. Only the first part is shown.</p>}</details>
    </div>
  );
}

/** Why CLEM linked this entry, and how the amount was shared out. */
function Matches({ entry: e }: { entry: EntryDetail }) {
  if (e.matches.length === 0) return null;
  return (
    <section className="stack">
      <h3>Matched to</h3>
      {e.matches.map((m) => {
        const [word, tone] = matchWords(m.status);
        return (
          <div key={m.id} className="entry-answer">
            <div className="row between"><strong>{m.expected}</strong><Badge tone={tone}>{word}</Badge></div>
            <table><tbody>
              <tr><th>Rule</th><td>{m.rule}</td></tr>
              {m.reason && <tr><th>Reason</th><td>{m.reason}</td></tr>}
              <tr><th>Planned</th><td>{exactMoney(m.expected_amount, e.currency)}</td></tr>
              <tr><th>{m.status === "suggested" ? "Would be used" : "Used for it"}</th><td>{exactMoney(m.amount, e.currency)}</td></tr>
              {m.charge > 0 && <tr><th>Bank charge</th><td>{exactMoney(m.charge, e.currency)}</td></tr>}
              {m.answered_by && <tr><th>Answered by</th><td>{m.answered_by}{m.answer_reason && `: ${m.answer_reason}`}</td></tr>}
            </tbody></table>
            {m.status === "suggested" && (e.may_match ? <MatchAnswer id={m.id} /> : <p className="soft">An analyst can answer.</p>)}
          </div>
        );
      })}
    </section>
  );
}

/** The typed reason stays when the screen refreshes. The error stays too, also when the answer is not possible any more. */
function AnswerForm({ entry: e }: { entry: EntryDetail }) {
  const [chosen, setChosen] = useState<EntryChoice["id"] | "">("");
  const [reason, setReason] = useState("");
  const [day, setDay] = useState("");
  const send = useSend(() => { setReason(""); setChosen(""); });
  const choice = e.answers.find((a) => a.id === chosen);
  function submit(event: FormEvent) {
    event.preventDefault();
    if (choice) send.mutate(() => feedsApi.answerEntry(e.id, { answer: choice.id, reason, version: e.version, ...(choice.id === "date" ? { booking_date: day } : {}) }));
  }
  if (e.answers.length === 0) return <Problem error={send.error} />;
  if (!e.may_answer) return <p className="soft">An analyst, a treasurer or the on-call senior can answer.</p>;
  return (
    <form className="stack entry-answer" onSubmit={submit}>
      <fieldset>
        <legend>What is this entry?</legend>
        {e.answers.map((a) => (
          <label key={a.id} className="entry-choice"><input type="radio" name="answer" checked={chosen === a.id} onChange={() => setChosen(a.id)} />{a.label}</label>
        ))}
      </fieldset>
      {choice && <Notice tone="blue">{change(e.usable_now, choice.usable_after, e.currency)}</Notice>}
      {chosen === "date" && <label>Booking date<input type="date" value={day} onChange={(event) => setDay(event.target.value)} required /></label>}
      <label>Reason<textarea rows={2} value={reason} onChange={(event) => setReason(event.target.value)} required minLength={3} maxLength={400} placeholder="How do you know this?" /></label>
      <Problem error={send.error} />
      <div><Button type="submit" kind="main" disabled={!choice || send.isPending}>{send.isPending ? "Saving…" : "Save the answer"}</Button></div>
    </form>
  );
}
