import { useState } from "react";
import { useSend } from "@/api/hooks";
import type { CaseDetail } from "@/api/types";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Problem } from "@/components/ui/Status";
import { DraftMessage } from "./DraftMessage";
import "./agent.css";

/** What the agent found. It only reads records. People decide. */
export function AgentPanel({ data: c }: { data: CaseDetail }) {
  const start = useSend<{ started: boolean }>();
  const opinion = useSend();
  const [asked, setAsked] = useState<number | null>(null);
  const found = c.investigation;
  const busy = c.investigating || start.isPending;
  const rate = (useful: boolean) => {
    setAsked(found?.id ?? null);
    opinion.mutate({ path: `/cases/${c.id}/opinion`, body: { about: "explanation", useful, reason: "" } });
  };
  return (
    <Panel title="Why did this happen?"
      side={c.step !== "closed" && (
        <Button disabled={busy} onClick={() => start.mutate({ path: `/cases/${c.id}/investigate` })}>
          {busy ? "Looking…" : found ? "Look again" : "Investigate"}
        </Button>
      )}>
      <Problem error={start.error} />
      {!found && <p className="soft">{busy ? "The agent is reading the records. This takes less than a minute." : "Nobody has looked into this yet."}</p>}
      {found && (
        <div className="stack">
          <p className="agent-cause">{found.cause}</p>
          <ul className="claims">
            {found.claims.map((claim, i) => (
              <li key={i}>{claim.text} <span className="records">{claim.records.map((r) => <Record key={r} id={r} />)}</span></li>
            ))}
          </ul>
          <div className="row small soft">
            <Badge tone={found.mode === "agent" ? "teal" : "grey"}>{found.mode === "agent" ? "Written by AI" : "Fixed template"}</Badge>
            <span>{found.mode === "agent" && `${found.tool_calls.length} reads in ${found.seconds} seconds. `}{found.note}</span>
          </div>
          {found.rejected_claims.length > 0 && (
            <details className="small">
              <summary>{found.rejected_claims.length} {found.rejected_claims.length === 1 ? "claim was" : "claims were"} removed</summary>
              <ul className="claims">{found.rejected_claims.map((x, i) => <li key={i}>{x.text} <em>{x.problem}</em></li>)}</ul>
            </details>
          )}
          <DraftMessage key={found.id} text={found.draft} />
          <div className="row small">
            {asked === found.id && opinion.isSuccess ? <span className="soft">Thank you. Your answer was saved.</span> : (
              <>
                <span>Was this explanation useful?</span>
                <Button disabled={opinion.isPending} onClick={() => rate(true)}>Yes</Button>
                <Button disabled={opinion.isPending} onClick={() => rate(false)}>No</Button>
              </>
            )}
          </div>
          <Problem error={opinion.error} />
        </div>
      )}
      {c.messages.map((m) => (
        <blockquote key={m.id}>
          <div className="small soft">Message from the bank. Topic: <strong>{m.category}</strong>{m.read_by && ` (read by ${m.read_by})`}</div>
          {m.text}
        </blockquote>
      ))}
    </Panel>
  );
}

const KINDS: Record<string, string> = {
  FL: "Expected cash", MV: "Cash movement", EV: "Bank message", FD: "Bank feed", PI: "Payment", CARD: "Decision card", HIST: "Past receipts",
};

function Record({ id }: { id: string }) {
  return <span className="record" title={`${KINDS[id.split("-")[0]] ?? "Record"} ${id.split("-").slice(1).join("-")}`}>{id}</span>;
}
