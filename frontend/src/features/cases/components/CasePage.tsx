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
import { Tabs } from "@/components/ui/Tabs";
import { STEP_NAMES, STEPS } from "@/components/ui/words";
import { time, timeLeft } from "@/lib/format";
import { AgentPanel } from "../../agent/components/AgentPanel";
import { DecisionCard } from "../../decision/components/card/DecisionCard";
import { DecisionPanel } from "./decision/DecisionPanel";
import { FundingCheck } from "./decision/FundingCheck";
import { PaymentList } from "./decision/PaymentList";
import { Evidence } from "./evidence/Evidence";
import { Timeline } from "./evidence/Timeline";
import { MarkPanel } from "./review/MarkPanel";
import { OpeningQuestion } from "./review/OpeningQuestion";
import { OwnQuestions } from "./review/OwnQuestions";
import { ReviewPanel } from "./review/ReviewPanel";
import "./case.css";

export function CasePage({ id }: { id: number }) {
  const query = useCase(id);
  return (
    <div className="stack case">
      <Link href="/" className="small">Back to all cases</Link>
      <Loaded query={query}>{(c) => <CaseView key={c.id} data={c} />}</Loaded>
    </div>
  );
}

/** First the advice with everything a person can do about it. Then the reading, one part at a time. */
function CaseView({ data: c }: { data: CaseDetail }) {
  const toMatch = c.can.match ? c.suggested_matches.length : 0;
  return (
    <>
      <Header data={c} />
      {c.outcome && c.step !== "resolving" && (
        <Notice tone="green"><strong>What really happened.</strong> {c.outcome.note}</Notice>
      )}
      <PaymentList data={c} />
      <div className="split">
        <div>
          {c.card ? <DecisionCard data={c} card={c.card} /> : (
            <Panel title="No payment decision is needed">
              <p>{c.timeline[0]?.text}</p>
            </Panel>
          )}
        </div>
        <div className="stack">
          {c.opening_question && <OpeningQuestion data={c} ask={c.opening_question} />}
          <OwnQuestions data={c} />
          <FundingCheck data={c} />
          <DecisionPanel data={c} />
          <MarkPanel data={c} />
          <ReviewPanel data={c} />
        </div>
      </div>
      <Tabs label="More about this case" tabs={[
        { id: "why", name: "Why did this happen?", content: <AgentPanel data={c} /> },
        ...(c.expected ? [{ id: "money", name: "The missing money", alert: toMatch ? `${toMatch} to check` : undefined, content: <Evidence data={c} /> }] : []),
        { id: "history", name: "History", content: <Timeline data={c} /> },
      ]} />
    </>
  );
}

function Header({ data: c }: { data: CaseDetail }) {
  const at = STEPS.indexOf(c.step);
  return (
    <Panel>
      <div className="row between">
        <div className="case-title">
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
