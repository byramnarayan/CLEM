/**
 * File:    src/features/cases/components/review/ReviewPanel.tsx
 * Feature: cases
 * Moved:   from src/features/case/review/ReviewPanel.tsx. Only the imports changed.
 */
import { useState } from "react";
import { casesApi } from "@/api/cases/requests";
import type { CaseDetail } from "@/api/cases/types";
import { useSend } from "@/api/core/useSend";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Panel } from "@/components/ui/Panel";
import { ReasonForm } from "@/components/ui/ReasonForm";
import { Problem } from "@/components/ui/Status";

type Task = "disagree" | "dismiss" | "finish";
const SAVED: Record<string, string> = {
  confirm: "Saved: you checked this and it is real.", agree: "Saved: you agree with the advice.", disagree: "Saved: you do not agree with the advice.",
};

export function ReviewPanel({ data: c }: { data: CaseDetail }) {
  const [task, setTask] = useState<Task | null>(null);
  const [saved, setSaved] = useState("");
  const send = useSend();
  function run(name: string, request: () => Promise<unknown>) {
    send.mutate(request, { onSuccess: () => { setTask(null); setSaved(SAVED[name] ?? ""); } });
  }
  if (c.step === "closed") return null;
  return (
    <Panel title="Your review">
      <div className="stack">
        {c.can.review && (
          <div className="row">
            <Button disabled={send.isPending} onClick={() => run("confirm", () => casesApi.confirm(c.id))}>It is a real problem</Button>
            {c.can.dismiss && <Button onClick={() => setTask("dismiss")}>Dismiss…</Button>}
            {c.can.finish && <Button kind="main" onClick={() => setTask("finish")}>I have handled it…</Button>}
          </div>
        )}
        {c.card && (
          <div className="row small">
            <span>Do you agree with the advice?</span>
            <Button disabled={send.isPending} onClick={() => run("agree", () => casesApi.opinion(c.id, { about: "advice", useful: true, reason: "" }))}>Yes</Button>
            <Button disabled={send.isPending} onClick={() => setTask("disagree")}>No…</Button>
          </div>
        )}
        {saved && <p className="small soft" role="status">{saved}</p>}
        <Problem error={task ? null : send.error} />
      </div>
      {task === "disagree" && (
        <Dialog title="You do not agree with the advice" onClose={() => setTask(null)}>
          <ReasonForm label="What would be better, and why?" action="Save" busy={send.isPending} error={send.error}
            onSend={(reason) => run("disagree", () => casesApi.opinion(c.id, { about: "advice", useful: false, reason }))} />
        </Dialog>
      )}
      {task === "dismiss" && (
        <Dialog title="Dismiss this case" onClose={() => setTask(null)}>
          <ReasonForm choices={c.reasons.dismiss} label="In your own words" action="Dismiss" danger busy={send.isPending} error={send.error}
            onSend={(reason, reason_code) => run("dismiss", () => casesApi.dismiss(c.id, reason, reason_code))} />
        </Dialog>
      )}
      {task === "finish" && (
        <Dialog title="What was done?" onClose={() => setTask(null)}>
          <ReasonForm label="For example: Meridian Bank will take the second credit back today." action="Save" busy={send.isPending}
            error={send.error} onSend={(note) => run("finish", () => casesApi.finish(c.id, note))} />
        </Dialog>
      )}
    </Panel>
  );
}
