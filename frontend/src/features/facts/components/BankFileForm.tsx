/**
 * File:    src/features/facts/components/BankFileForm.tsx
 * Feature: facts
 * Moved:   from src/features/feeds/BankFileForm.tsx. Only the imports changed.
 */
import { type FormEvent, useState } from "react";
import { useSend } from "@/api/core/useSend";
import { feedsApi } from "@/api/feeds/requests";
import type { BankFileAnswer } from "@/api/feeds/types";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Notice, Problem } from "@/components/ui/Status";

/** Loads a bank file by hand. A real bank connection would call the same address. */
export function BankFileForm() {
  const [format, setFormat] = useState("camt.054");
  const [source, setSource] = useState("Meridian Bank");
  const [text, setText] = useState("");
  const send = useSend<BankFileAnswer>();
  const held = send.data?.held?.length ?? 0;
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
        {send.data && <Notice tone="green">Read {send.data.entries} entries: {send.data.new} new, {send.data.already_known} already known.</Notice>}
        {held > 0 && <Notice tone="amber">{held} {held === 1 ? "entry is" : "entries are"} held and not counted. See the list of held entries above.</Notice>}
        <div><Button type="submit" kind="main" disabled={send.isPending}>{send.isPending ? "Reading…" : "Read the file"}</Button></div>
      </form>
    </Panel>
  );
}
