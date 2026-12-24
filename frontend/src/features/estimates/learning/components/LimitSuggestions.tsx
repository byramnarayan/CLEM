/**
 * File:    src/features/estimates/learning/components/LimitSuggestions.tsx
 * Feature: estimates
 * Moved:   from src/features/learning/LimitSuggestions.tsx. Only the imports changed.
 */
import { useSend } from "@/api/core/useSend";
import { learningApi } from "@/api/learning/requests";
import type { LearningView } from "@/api/learning/types";
import { useMe } from "@/auth/AuthContext";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Empty, Problem } from "@/components/ui/Status";

export function LimitSuggestions({ data }: { data: LearningView }) {
  const may = useMe().may.includes("change_limit");
  const send = useSend();
  const answer = (id: number, approve: boolean) => send.mutate(() => learningApi.answerLimit(id, approve));
  return (
    <Panel title="Suggested waiting times">
      {data.limits.length === 0 && <Empty>None yet. After three false alarms for one bank, CLEM suggests a longer wait for it.</Empty>}
      {data.limits.map((s) => (
        <article key={s.id} className="model">
          <div className="row between">
            <strong>{s.party}: wait {s.new} minutes, not {s.old}</strong>
            {s.status !== "pending" && <Badge tone={s.status === "accepted" ? "green" : "grey"}>{s.status === "accepted" ? "Accepted" : "Rejected"} by {s.decided_by}</Badge>}
          </div>
          <p className="small soft">{s.evidence}</p>
          {s.status === "pending" && (may ? (
            <div className="row">
              <Button kind="main" disabled={send.isPending} onClick={() => answer(s.id, true)}>Accept</Button>
              <Button disabled={send.isPending} onClick={() => answer(s.id, false)}>Reject</Button>
            </div>
          ) : <p className="small soft">A treasurer or the senior decides this.</p>)}
        </article>
      ))}
      <Problem error={send.error} />
    </Panel>
  );
}
