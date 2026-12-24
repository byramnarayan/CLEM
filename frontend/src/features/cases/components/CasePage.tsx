/**
 * File:    src/features/cases/components/CasePage.tsx
 * Feature: cases
 * Moved:   from src/features/case/CasePage.tsx. Only the imports changed.
 */
"use client";

import Link from "next/link";
import { useCase } from "@/api/cases/hooks";
import type { CaseDetail } from "@/api/cases/types";
import { Badge } from "@/components/ui/Badge";
import { Panel } from "@/components/ui/Panel";
import { Loaded, Notice } from "@/components/ui/Status";
import { STEP_NAMES, STEPS } from "@/components/ui/words";
import { time, timeLeft } from "@/lib/format";
import { AgentPanel } from "../../agent/components/AgentPanel";
import { DecisionCard } from "../../decision/components/card/DecisionCard";
import { DecisionPanel } from "./decision/DecisionPanel";
import { Evidence } from "./evidence/Evidence";
import { Timeline } from "./evidence/Timeline";
import { MarkPanel } from "./review/MarkPanel";
import { ReviewPanel } from "./review/ReviewPanel";
import "./case.css";

export function CasePage({ id }: { id: number }) {
  const query = useCase(id);
  return (
    <div className="stack">
      <Link href="/">Back to all cases</Link>
      <Loaded query={query}>{(c) => <CaseView key={c.id} data={c} />}</Loaded>
    </div>
  );
}

function CaseView({ data: c }: { data: CaseDetail }) {
  return (
    <>
      <Header data={c} />
      {c.outcome && c.step !== "resolving" && (
        <Notice tone="green"><strong>What really happened.</strong> {c.outcome.note}</Notice>
      )}
      <div className="split">
        <div className="stack">
          {c.card ? <DecisionCard data={c} card={c.card} /> : (
            <Panel title="No payment decision is needed">
              <p>{c.timeline[0]?.text}</p>
            </Panel>
          )}
          <DecisionPanel data={c} />
          <AgentPanel data={c} />
        </div>
        <div className="stack">
          <MarkPanel data={c} />
          <Evidence data={c} />
          <ReviewPanel data={c} />
          <Timeline data={c} />
        </div>
      </div>
    </>
  );
}

function Header({ data: c }: { data: CaseDetail }) {
  const at = STEPS.indexOf(c.step);
  return (
    <Panel>
      <div className="row between">
        <div>
          <h1>{c.title}</h1>
          <div className="row soft small">
            {c.critical && <Badge tone="red">Critical</Badge>}
            {c.escalated && <Badge tone="amber">Taken over by the senior</Badge>}
            <span>{c.type_name}{c.account && `, ${c.account}`}. Owner: {c.owner.name}</span>
          </div>
        </div>
        {c.clock_ends_at && c.step !== "closed" && c.step !== "accepting" && (
          <div className="case-clock">
            <span className="small">{c.clock_label}</span>
            <strong>{time(c.clock_ends_at)}</strong>
            <span className="small">{timeLeft(c.now, c.clock_ends_at)}</span>
          </div>
        )}
      </div>
      <ol className="steps">
        {STEPS.map((step, i) => (
          <li key={step} className={i < at ? "step-done" : i === at ? "step-now" : ""} aria-current={i === at ? "step" : undefined}>
            {STEP_NAMES[step]}
          </li>
        ))}
      </ol>
    </Panel>
  );
}
