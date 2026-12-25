/**
 * File:    src/features/settings/components/people/PeopleChanges.tsx
 * Feature: settings
 * Purpose: What waits for a second person, and every earlier answer. The code is shown once, to the person who approves.
 */
import { useState } from "react";
import { authApi } from "@/api/auth/requests";
import type { Approved, PeopleView, PersonChange } from "@/api/auth/types";
import { useSend } from "@/api/core/useSend";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Panel } from "@/components/ui/Panel";
import { ReasonForm } from "@/components/ui/ReasonForm";
import { Notice, Problem } from "@/components/ui/Status";
import { dateTime } from "@/lib/format";
import { changeWords } from "../../services/people";

export function PeopleChanges({ data }: { data: PeopleView }) {
  const [made, setMade] = useState<Approved | null>(null);
  const [refusing, setRefusing] = useState<PersonChange | null>(null);
  const send = useSend(() => setRefusing(null));
  const answer = (c: PersonChange, approve: boolean, reason = "") => send.mutate(async () => {
    const said = await authApi.answerPerson(c.id, approve, reason);
    if (said.code) setMade(said);
    return { ok: true };
  });
  const waiting = data.changes.filter((c) => c.status === "pending"), done = data.changes.filter((c) => c.status !== "pending");
  const words = (c: PersonChange) => changeWords(c, data.roles);
  return (
    <>
      {waiting.length > 0 && (
        <Panel title="Waits for a second person">
          {waiting.map((c) => (
            <div key={c.id} className="row spread">
              <div><strong>{c.name}</strong> {words(c)}<div className="small soft">Asked by {c.asked_by}. Reason: {c.reason}</div></div>
              {c.may_answer ? (
                <div className="row">
                  <Button kind="main" disabled={send.isPending} onClick={() => answer(c, true)}>Approve</Button>
                  <Button disabled={send.isPending} onClick={() => setRefusing(c)}>Reject</Button>
                </div>
              ) : <Badge tone="amber">Waiting for another person</Badge>}
            </div>
          ))}
          {!refusing && <Problem error={send.error} />}
        </Panel>
      )}
      {done.length > 0 && (
        <details>
          <summary>Earlier changes ({done.length})</summary>
          <ul className="small">
            {done.map((c) => (
              <li key={c.id}><strong>{c.name}</strong> {words(c)}. {c.reason}. Asked by {c.asked_by}, {dateTime(c.asked_at)}.{" "}
                {c.answered_by && `${c.status === "approved" ? "Approved" : "Rejected"} by ${c.answered_by}.`} {c.answer_reason}</li>
            ))}
          </ul>
        </details>
      )}
      {refusing && (
        <Dialog title={`Reject: ${refusing.name}`} onClose={() => setRefusing(null)}>
          <ReasonForm label="Why?" action="Reject" danger busy={send.isPending} error={send.error} onSend={(text) => answer(refusing, false, text)} />
        </Dialog>
      )}
      {made && (
        <Dialog title={`Code for ${made.name}`} onClose={() => setMade(null)}>
          <div className="stack">
            <p>Tell {made.name} this code, for example in a call. CLEM shows it only now, and nobody can read it later.</p>
            <p className="big-code">{made.code}</p>
            {made.sent ? <Notice tone="green">The link is on its way by email. It works for 24 hours.</Notice>
              : <Notice tone="amber">The email could not be sent. The Admin can open the list of people and choose “Send the link again”.</Notice>}
          </div>
        </Dialog>
      )}
    </>
  );
}
