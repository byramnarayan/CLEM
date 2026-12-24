/**
 * File:    src/features/agent/components/proof/HowItWorked.tsx
 * Feature: agent
 * Moved:   from src/features/case/agent/proof/HowItWorked.tsx. Only the imports changed.
 */
import type { Investigation } from "@/api/cases/types";
import { ClaimList } from "./ClaimList";
import { ReadList } from "./ReadList";

/** The agent's work, step by step: what it read, what CLEM checked, and what CLEM rejected. */
export function HowItWorked({ found }: { found: Investigation }) {
  if (found.mode === "template" && found.tool_calls.length === 0) {
    return (
      <details className="how">
        <summary>How the AI worked</summary>
        <p><strong>No AI was used for this explanation.</strong> {found.note}</p>
        <p className="small soft">Fixed rules wrote it from the records above. You can open each one.</p>
      </details>
    );
  }
  const rejected = found.rejected_claims;
  const answered = found.mode === "agent" || rejected.length > 0;
  return (
    <details className="how">
      <summary>How the AI worked</summary>
      {found.mode === "template"
        ? <p><strong>The AI's answer was not used for this explanation.</strong> {found.note}</p>
        : <p className="small soft">{found.model} answered in {found.seconds} seconds. It can only read. {found.note}</p>}
      <h4>What was read</h4>
      <ReadList found={found} />
      {answered && (
        <>
          <h4>What CLEM checked</h4>
          <ul className="checks">{found.checks.map((check) => <li key={check}>{check}</li>)}</ul>
          <h4>What CLEM rejected</h4>
          {rejected.length > 0 ? <ClaimList claims={rejected} records={found.records} />
            : <p className="small">Nothing. Every claim passed the checks.</p>}
        </>
      )}
    </details>
  );
}
