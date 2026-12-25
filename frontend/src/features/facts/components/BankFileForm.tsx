/**
 * File:    src/features/facts/components/BankFileForm.tsx
 * Feature: facts
 * Moved:   from src/features/feeds/BankFileForm.tsx. Only the imports changed.
 */
import Link from "next/link";
import { type FormEvent, useState } from "react";
import { useSend } from "@/api/core/useSend";
import { feedsApi } from "@/api/feeds/requests";
import type { BankFileAnswer } from "@/api/feeds/types";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Notice, Problem } from "@/components/ui/Status";
import { STATEMENT_WORDS } from "../services/words";

/** Loads a bank file by hand. A real bank connection would call the same address. */
export function BankFileForm() {
  const [format, setFormat] = useState("camt.054");
  const [source, setSource] = useState("Meridian Bank");
  const [text, setText] = useState("");
  const send = useSend<BankFileAnswer>();
  function submit(event: FormEvent) {
    event.preventDefault();
    send.mutate(() => feedsApi.sendBankFile({ format, source, text }));
  }
  return (
    <Panel title="Load a bank file">
      <form className="stack" onSubmit={submit}>
        <p className="small soft">Loading the same file twice is safe. CLEM counts each entry once.</p>
        <div className="row">
          <label>Format
            <select value={format} onChange={(e) => setFormat(e.target.value)}>
              {["camt.052", "camt.053", "camt.054", "mt940", "mt950"].map((f) => <option key={f}>{f}</option>)}
            </select>
          </label>
          <label>Sent by<input type="text" value={source} onChange={(e) => setSource(e.target.value)} required minLength={2} /></label>
          <label>File<input type="file" accept=".xml,.txt,.sta,.mt940" onChange={async (e) => setText((await e.target.files?.[0]?.text()) ?? "")} /></label>
        </div>
        <label>Or paste the text<textarea rows={6} value={text} onChange={(e) => setText(e.target.value)} required /></label>
        <Problem error={send.error} />
        {send.data && <LoadResult answer={send.data} />}
        <div><Button type="submit" kind="main" disabled={send.isPending}>{send.isPending ? "Reading…" : "Read the file"}</Button></div>
      </form>
    </Panel>
  );
}

/** What happened to each entry. Every count opens the entries behind it. */
function LoadResult({ answer: a }: { answer: BankFileAnswer }) {
  const counts: [number, string, string][] = [
    [a.counted, "counted", "counted"], [a.held?.length ?? 0, "held", "held"], [a.under_review, "under review", "under_review"],
    [a.reversed, "reversed", "reversed"], [a.already_known, "already known", a.file_known ? "all" : "copies"],
  ];
  return (
    <>
      <Notice tone="green">
        {a.file_known ? "CLEM already has this file, so nothing changed. " : ""}Read {a.entries} {a.entries === 1 ? "entry" : "entries"}:{" "}
        {counts.filter(([n]) => n > 0).map(([n, word, state], i) => (
          <span key={word}>{i > 0 && ", "}<Link href={`/feeds?tab=entries&state=${state}`}>{n} {word}</Link></span>
        ))}.
      </Notice>
      {a.statements.map((s) => (
        <Notice key={s.id} tone={s.state === "failed" ? "red" : s.state === "proven" ? "green" : "blue"}>
          Statement {s.number}: {STATEMENT_WORDS[s.state][0].toLowerCase()}. {s.reason} <Link href="/feeds?tab=statements">Open the statements</Link>
        </Notice>
      ))}
    </>
  );
}
