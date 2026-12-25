/**
 * File:    src/features/proof/components/RankingProof.tsx
 * Feature: proof
 * Purpose: CLEM's order beside "largest first" and "oldest first", with the mornings where CLEM was wrong.
 */
import type { Method, RankingTest } from "@/api/proof/types";
import { Badge } from "@/components/ui/Badge";
import { Panel } from "@/components/ui/Panel";

const METHODS: [Method, string][] = [["clem", "CLEM"], ["largest", "Largest first"], ["oldest", "Oldest first"]];

export function RankingProof({ test }: { test: RankingTest }) {
  const missed = test.cases.filter((c) => !c.right.clem).length;
  return (
    <Panel title="Which account first?" side={<Badge tone="amber">Made-up data</Badge>}>
      <div className="stack">
        <p className="small soft">
          {test.total} mornings with late money. People can look at only one account first. The right answer is the account that really lost
          the most. The CLEM team wrote these mornings, not an outside person, so this shows how the rule works and does not prove it for a real bank.
        </p>
        <div className="proof-figures">
          {METHODS.map(([id, name]) => <div key={id} className="proof-figure">{name}<strong>{test.right[id]} of {test.total}</strong></div>)}
        </div>
        <details>
          <summary>See every morning. CLEM was wrong in {missed}</summary>
          <div className="scroll-x">
            <table className="proof-cases">
              <thead><tr><th>Morning</th><th>Right answer</th>{METHODS.map(([id, name]) => <th key={id}>{name}</th>)}</tr></thead>
              <tbody>
                {test.cases.map((c) => (
                  <tr key={c.story}>
                    <td>{c.story}</td><td>{c.right_answer}</td>
                    {METHODS.map(([id]) => <td key={id}><Badge tone={c.right[id] ? "green" : "red"}>{c.chosen[id]}, {c.right[id] ? "right" : "wrong"}</Badge></td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </div>
    </Panel>
  );
}
