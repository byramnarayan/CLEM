/**
 * File:    src/features/cases/components/review/MarkPanel.tsx
 * Feature: cases
 * Moved:   from src/features/case/review/MarkPanel.tsx. Only the imports changed.
 */
import { useState } from "react";
import { casesApi } from "@/api/cases/requests";
import type { CaseDetail } from "@/api/cases/types";
import { useSend } from "@/api/core/useSend";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Panel } from "@/components/ui/Panel";
import { ReasonForm } from "@/components/ui/ReasonForm";
import { Notice, Problem } from "@/components/ui/Status";

/** Critical or not? People can agree or correct it, and CLEM learns from the answer. */
export function MarkPanel({ data: c }: { data: CaseDetail }) {
  const [changing, setChanging] = useState(false);
  const [agreed, setAgreed] = useState(false);
  const send = useSend(() => setChanging(false));
  const review = (critical: boolean, reason_code: string, reason: string) =>
    send.mutateAsync(() => casesApi.mark(c.id, { critical, reason_code, reason }));
  const { agree: _, ...reasons } = c.reasons.mark;
  const other = c.critical ? "not critical" : "critical";
  return (
    <Panel title="Is this critical?" side={<Badge tone={c.critical ? "red" : "grey"}>{c.critical ? "Critical" : "Not critical"}</Badge>}>
      <div className="stack">
        <p className="small soft">{c.why_marked}</p>
        {c.similar && (
          <Notice tone="blue">
            <strong>A similar past case was corrected.</strong> {c.similar.by} changed "{c.similar.case}" from {c.similar.old} to{" "}
            {c.similar.new}. Reason: {c.similar.reason}
          </Notice>
        )}
        {c.can.review && (
          <div className="row">
            <Button disabled={send.isPending || agreed} onClick={() => void review(c.critical, "agree", "").then(() => setAgreed(true), () => undefined)}>
              {agreed ? "You agreed" : "I agree"}
            </Button>
            <Button disabled={send.isPending} onClick={() => setChanging(true)}>Change to {other}</Button>
          </div>
        )}
        <Problem error={changing ? null : send.error} />
      </div>
      {changing && (
        <Dialog title={`Change to ${other}`} onClose={() => setChanging(false)}>
          <ReasonForm choices={reasons} label="In your own words. CLEM learns from this." action="Save the change"
            busy={send.isPending} error={send.error}
            onSend={(text, code) => void review(!c.critical, code, text).catch(() => undefined)} />
        </Dialog>
      )}
    </Panel>
  );
}
