/**
 * File:    src/features/estimates/learning/components/FeedbackList.tsx
 * Feature: estimates
 * Moved:   from src/features/learning/FeedbackList.tsx. Only the imports changed.
 */
import type { LearningView } from "@/api/learning/types";
import { Panel } from "@/components/ui/Panel";
import { Empty } from "@/components/ui/Status";
import { dateTime } from "@/lib/format";

const KINDS: Record<string, string> = { critical: "Critical mark", advice: "Advice", dismiss: "Dismissed", explanation: "Explanation" };

export function FeedbackList({ data }: { data: LearningView }) {
  return (
    <Panel title="Reviews from people">
      {data.feedback.length === 0 ? <Empty>No reviews yet. Open a case and agree with, or change, its critical mark.</Empty> : (
        <div className="scroll-x">
          <table>
            <thead><tr><th>Case</th><th>About</th><th>Change</th><th>Reason</th><th>By</th><th>What happened later</th></tr></thead>
            <tbody>
              {data.feedback.map((f) => (
                <tr key={f.id}>
                  <td>{f.case}</td><td>{KINDS[f.kind]}</td>
                  <td>{f.old === f.new ? "Agreed" : `${f.old} to ${f.new}`.replaceAll("_", " ")}</td>
                  <td>{f.reason}</td><td>{f.by}<div className="small soft">{dateTime(f.at)}</div></td><td className="small">{f.result}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  );
}
