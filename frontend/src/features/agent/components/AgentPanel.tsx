/**
 * File:    src/features/agent/components/AgentPanel.tsx
 * Feature: agent
 * Moved:   from src/features/case/agent/AgentPanel.tsx. Only the imports changed.
 */
import { useState } from "react";
import { casesApi } from "@/api/cases/requests";
import type { CaseDetail } from "@/api/cases/types";
import { useSend } from "@/api/core/useSend";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Problem } from "@/components/ui/Status";
import { DraftMessage } from "./DraftMessage";
import { ClaimList } from "./proof/ClaimList";
import { HowItWorked } from "./proof/HowItWorked";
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
    opinion.mutate(() => casesApi.opinion(c.id, { about: "explanation", useful, reason: "" }));
  };
  return (
    <Panel title="Why did this happen?"
      side={c.step !== "closed" && (
        <Button disabled={busy} onClick={() => start.mutate(() => casesApi.investigate(c.id))}>
          {busy ? "Looking…" : found ? "Look again" : "Investigate"}
        </Button>
      )}>
      <Problem error={start.error} />
      {!found && <p className="soft">{busy ? "The agent is reading the records. This takes less than a minute." : "Nobody has looked into this yet."}</p>}
      {found && (
        <div className="stack">
          <p className="agent-cause">{found.cause}</p>
          <ClaimList claims={found.claims} records={found.records} />
          <div><Badge tone={found.mode === "agent" ? "teal" : "grey"}>{found.mode === "agent" ? "Written by AI" : "Fixed template"}</Badge></div>
          <HowItWorked found={found} />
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
