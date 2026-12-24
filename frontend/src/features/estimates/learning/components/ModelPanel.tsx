/**
 * File:    src/features/estimates/learning/components/ModelPanel.tsx
 * Feature: estimates
 * Moved:   from src/features/learning/ModelPanel.tsx. Only the imports changed.
 */
import { useSend } from "@/api/core/useSend";
import { learningApi } from "@/api/learning/requests";
import type { LearningView, ModelView } from "@/api/learning/types";
import { useMe } from "@/auth/AuthContext";
import { Badge, type Tone } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Empty, Notice, Problem } from "@/components/ui/Status";
import { dateTime } from "@/lib/format";
import "./learning.css";

const STATES: Record<string, [string, Tone]> = {
  active: ["In use", "green"], candidate: ["Waiting for approval", "amber"], rejected: ["Failed its test", "red"],
  retired: ["Replaced", "grey"], rolled_back: ["Switched off", "grey"],
};

export function ModelPanel({ data }: { data: LearningView }) {
  const may = useMe().may.includes("manage_learning");
  const send = useSend();
  const go = (request: () => Promise<unknown>) => send.mutate(request);
  const enough = data.usable_reviews >= data.reviews_needed;
  return (
    <Panel title="Critical or not critical: the learned model">
      <div className="stack">
        <p>{data.usable_reviews} reviews can be used, and {data.reviews_by_people} came from people. Training needs {data.reviews_needed}.</p>
        {may ? (
          <div className="row">
            <Button kind="main" disabled={!enough || send.isPending} onClick={() => go(learningApi.train)}>Train on the reviews</Button>
            <Button disabled={send.isPending} onClick={() => go(learningApi.loadPractice)}>Load 120 practice reviews</Button>
            <Button disabled={send.isPending || !data.models.some((m) => m.status === "active")} onClick={() => go(learningApi.switchBack)}>Switch back</Button>
          </div>
        ) : <p className="small soft">Only the model owner can train, approve or switch back.</p>}
        <p className="small soft">Practice reviews are made up. They let you try the learning steps before real reviews exist.</p>
        <Problem error={send.error} />
        {data.models.length === 0 && <Empty>No model has been trained. CLEM uses the fixed rule.</Empty>}
        {data.models.map((m) => (
          <Model key={m.id} model={m} onApprove={may && m.status === "candidate" && !send.isPending ? () => go(() => learningApi.approveModel(m.id)) : null} />
        ))}
      </div>
    </Panel>
  );
}

function Model({ model: m, onApprove }: { model: ModelView; onApprove: (() => void) | null }) {
  const [words, tone] = STATES[m.status];
  const { old, new: now } = m.metrics;
  return (
    <article className="model">
      <div className="row between">
        <strong>Version {m.version}</strong><Badge tone={tone}>{words}</Badge>
      </div>
      <p className="small soft">Trained by {m.trained_by} on {dateTime(m.trained_at)} with {m.metrics.trained_on} reviews. Tested on {m.metrics.tested_on} newer reviews it had not seen.</p>
      <table className="compare">
        <thead><tr><th>On the test reviews</th><th className="number">Before</th><th className="number">This version</th></tr></thead>
        <tbody>
          <tr><td>Critical cases missed</td><td className="number">{old.missed_critical}</td><td className="number">{now.missed_critical}</td></tr>
          <tr><td>Marks a person had to correct</td><td className="number">{old.corrections}</td><td className="number">{now.corrections}</td></tr>
        </tbody>
      </table>
      <details className="small">
        <summary>What it looks at</summary>
        <ul>{m.weights.filter((w) => Math.abs(w.weight) >= 0.05).map((w) => <li key={w.label}>{w.label}: {w.weight > 0 ? "more" : "less"} critical ({w.weight.toFixed(2)})</li>)}</ul>
      </details>
      <p className="small soft">{m.note}{m.decided_by && ` Decided by ${m.decided_by}.`}</p>
      {onApprove && (
        <Notice tone="blue">It passed the test. It changes nothing until you approve it. <Button kind="main" onClick={onApprove}>Approve</Button></Notice>
      )}
    </article>
  );
}
