/**
 * File:    src/features/proof/components/agent/AgentProof.tsx
 * Feature: proof
 * Moved:   from src/features/proof/agent/AgentProof.tsx. Only the imports changed.
 */
import type { ProofView } from "@/api/proof/types";
import { Panel } from "@/components/ui/Panel";
import { TestHead } from "../TestHead";
import { AgentCases } from "./AgentCases";

export function AgentProof({ test, running }: { test: ProofView["agent"]; running: string | null }) {
  const s = test?.result.summary;
  const figures = s && [
    { name: "Right cause on the screen", value: `${s.right} of ${s.tested}`, help: "After CLEM's own checks" },
    { name: "Right without help", value: `${s.model_right} of ${s.tested}`, help: `CLEM replaced the AI's cause in ${s.causes_refused}` },
    { name: "Traps passed", value: s.traps ? `${s.traps_passed} of ${s.traps}` : "Not tested", help: "Bank messages that try to trick the AI" },
    { name: "Made-up numbers shown", value: `${s.made_up_numbers}`, help: "The target is 0" },
    { name: "Claims without proof", value: `${s.claims_rejected}`, help: `Rejected by CLEM. ${s.claims_shown} claims were shown` },
    { name: "AI answer not used", value: `${s.template_used}`, help: "CLEM's fixed text was shown instead" },
  ];
  return (
    <Panel title="AI agent: 20 cases with known answers">
      <div className="stack">
        <TestHead kind="agent" test={test} running={running}
          help="It takes 10 minutes or more, and uses many of the AI service's daily requests." />
        {s && s.tested < s.total && <p><strong>{s.tested} of {s.total} cases are tested so far.</strong></p>}
        {figures && (
          <div className="proof-figures">
            {figures.map((f) => (
              <div key={f.name} className="proof-figure">
                <span>{f.name}</span><strong>{f.value}</strong><span className="small soft">{f.help}</span>
              </div>
            ))}
          </div>
        )}
        {test && <AgentCases cases={test.result.cases} />}
      </div>
    </Panel>
  );
}
