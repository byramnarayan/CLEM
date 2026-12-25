/**
 * File:    src/features/facts/components/upload/UploadPanel.tsx
 * Feature: facts
 * Moved:   from src/features/feeds/upload/UploadPanel.tsx. Only the imports changed.
 */
import { useState } from "react";
import { useSend } from "@/api/core/useSend";
import { feedsApi } from "@/api/feeds/requests";
import type { UploadAnswer } from "@/api/feeds/types";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Problem } from "@/components/ui/Status";
import { type Kind, KINDS, needsApproval, rowCount } from "../../services/uploads";
import { UploadResult } from "./UploadResult";

const NUMBERS = { "1,234.56": "1,234.56", "1.234,56": "1.234,56", "12,34,567.89": "12,34,567.89 (Indian)" };

/** First check, then load. The server runs the same checks both times. */
export function UploadPanel() {
  const [kind, setKind] = useState<Kind>("expected_flows");
  const [numbers, setNumbers] = useState<keyof typeof NUMBERS>("1,234.56");
  const [file, setFile] = useState<File | null>(null);
  const send = useSend<UploadAnswer>();
  const go = (step: "check" | "load") => {
    if (!file) return;
    const choices = { kind, number_format: numbers };
    send.mutate(() => (step === "check" ? feedsApi.checkUpload(file, choices) : feedsApi.loadUpload(file, choices)));
  };
  /** An old answer must not stay next to a new choice. */
  const change = (action: () => void) => { action(); send.reset(); };
  const answer = send.data;
  // Good rows can load while bad rows wait. An accounts, banks or names file must be right as a whole.
  const ready = answer && !answer.saved && !answer.refused && answer.new + answer.quarantined > 0;
  return (
    <Panel title="Load your own data from CSV or Excel">
      <div className="stack">
        <p className="small soft">CLEM checks every row first. {needsApproval(kind) ? `If one row has a mistake, nothing is loaded. After loading, a senior must approve in Settings.${kind === "holidays" ? " Load every holiday of the year together: a later day that is not in the file is taken away." : ""}` : "Good rows load. A row with a mistake waits in Quarantine and never counts."} Loading the same file twice is safe.</p>
        <div className="row">
          <label>What is in the file?
            <select value={kind} disabled={send.isPending} onChange={(e) => change(() => setKind(e.target.value as typeof kind))}>
              {Object.entries(KINDS).map(([key, words]) => <option key={key} value={key}>{words}</option>)}
            </select>
          </label>
          <label>How are numbers written?
            <select value={numbers} disabled={send.isPending} onChange={(e) => change(() => setNumbers(e.target.value as typeof numbers))}>
              {Object.entries(NUMBERS).map(([key, words]) => <option key={key} value={key}>{words}</option>)}
            </select>
          </label>
          <label>File
            <input type="file" accept=".csv,.xlsx" disabled={send.isPending} onClick={(e) => { e.currentTarget.value = ""; }}
              onChange={(e) => { const chosen = e.target.files?.[0] ?? null; change(() => setFile(chosen)); }} />
          </label>
        </div>
        <p className="small">
          Sample file with today's date: <a href={feedsApi.sampleUrl(kind, "csv")} download>CSV</a>{" or "}
          <a href={feedsApi.sampleUrl(kind, "xlsx")} download>Excel</a>.{" "}
          Or <a href={feedsApi.packUrl} download>all files to try a new bank</a> in one zip.
        </p>
        <div className="row">
          <Button kind={ready ? undefined : "main"} disabled={!file || send.isPending} onClick={() => go("check")}>{send.isPending ? "Working…" : "Check the file"}</Button>
          {ready && <Button kind="main" onClick={() => go("load")}>Load {rowCount(answer.new)}{answer.quarantined > 0 && ` and keep ${answer.quarantined} waiting`}</Button>}
        </div>
        <Problem error={send.error} />
        {answer && <UploadResult answer={answer} kind={kind} />}
      </div>
    </Panel>
  );
}
