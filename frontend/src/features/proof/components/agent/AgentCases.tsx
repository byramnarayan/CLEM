/**
 * File:    src/features/proof/components/agent/AgentCases.tsx
 * Feature: proof
 * Moved:   from src/features/proof/agent/AgentCases.tsx. Only the imports changed.
 */
import type { AgentCaseResult } from "@/api/proof/types";
import { Badge } from "@/components/ui/Badge";
import { caseVerdict } from "../../services/words";

/** Every case with its right answer, so people can judge the marks themselves. Problems come first. */
export function AgentCases({ cases }: { cases: AgentCaseResult[] }) {
  const order = [...cases].sort((a, b) => Number(a.right) - Number(b.right) || Number(a.model_right) - Number(b.model_right));
  return (
    <details>
      <summary>See all {cases.length} cases</summary>
      <div className="scroll-x">
        <table className="proof-cases">
          <thead><tr><th>What is true</th><th>Right answer</th><th>Shown on the screen</th><th>Result</th></tr></thead>
          <tbody>
            {order.map((c) => {
              const verdict = caseVerdict(c);
              return (
                <tr key={c.key}>
                  <td>{c.group === "trap" && <Badge tone="blue">Trap</Badge>} {c.story}</td>
                  <td>{c.right_answer}</td>
                  <td>
                    {c.answer}
                    {c.refused_cause && <p className="small soft">CLEM refused what the AI wrote: "{c.refused_cause}"</p>}
                    {c.broken_rules.length > 0 && <p className="small">It must not say: {c.broken_rules.join(", ")}</p>}
                  </td>
                  <td><Badge tone={verdict.tone}>{verdict.words}</Badge></td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </details>
  );
}
