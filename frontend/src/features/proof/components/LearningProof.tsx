/**
 * File:    src/features/proof/components/LearningProof.tsx
 * Feature: proof
 * Moved:   from src/features/proof/LearningProof.tsx. Only the imports changed.
 */
import Link from "next/link";
import type { ProofView } from "@/api/proof/types";
import { Badge } from "@/components/ui/Badge";
import { Panel } from "@/components/ui/Panel";
import { dateTime } from "@/lib/format";

export function LearningProof({ model }: { model: ProofView["learning"] }) {
  const m = model?.metrics;
  return (
    <Panel title="Learning from people's corrections">
      {!m || !model ? <p className="small soft">Not tested yet. The model owner can train it on the <Link href="/learning">Learning</Link> screen.</p> : (
        <div className="stack">
          <p className="small soft">
            Version {model.version}, trained on {dateTime(model.trained_at)} with {m.trained_on} reviews, and tested on {m.tested_on} newer ones.
          </p>
          <table className="compare">
            <thead><tr><th>On the test reviews</th><th className="number">Before</th><th className="number">After</th></tr></thead>
            <tbody>
              <tr><td>Critical cases missed</td><td className="number">{m.old.missed_critical}</td><td className="number">{m.new.missed_critical}</td></tr>
              <tr><td>Marks a person had to correct</td><td className="number">{m.old.corrections}</td><td className="number">{m.new.corrections}</td></tr>
            </tbody>
          </table>
          <p className="small"><Badge tone={m.passed ? "green" : "red"}>{m.passed ? "Passed" : "Failed"}</Badge> {m.reason}</p>
        </div>
      )}
    </Panel>
  );
}
