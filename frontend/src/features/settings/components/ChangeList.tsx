/**
 * File:    src/features/settings/components/ChangeList.tsx
 * Feature: settings
 * Moved:   from src/features/settings/ChangeList.tsx. Only the imports changed.
 */
import { useSend } from "@/api/core/useSend";
import { settingsApi } from "@/api/settings/requests";
import type { SettingsView } from "@/api/settings/types";
import { useMe } from "@/auth/AuthContext";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Problem } from "@/components/ui/Status";
import { show } from "../services/values";

export function ChangeList({ data }: { data: SettingsView }) {
  const me = useMe();
  const send = useSend();
  const unit = (key: string) => data.settings.find((s) => s.key === key)?.unit ?? "";
  if (data.changes.length === 0) return null;
  const answer = (id: number, approve: boolean) => send.mutate(() => settingsApi.answerChange(id, approve));
  return (
    <Panel title="Requested changes">
      <div className="scroll-x">
        <table>
          <tbody>
            {data.changes.map((c) => (
              <tr key={c.id}>
                <td><strong>{c.label}</strong>: {show(c.old, unit(c.key))} to {show(c.new, unit(c.key))}
                  <div className="small soft">Asked by {c.asked_by.name}. Reason: {c.reason}</div></td>
                <td>
                  {c.status !== "pending" ? <Badge tone={c.status === "approved" ? "green" : "grey"}>{c.status === "approved" ? "Approved" : "Rejected"} by {c.answered_by?.name}</Badge>
                    : me.may.includes("change_setting") && me.id !== c.asked_by.id ? (
                      <div className="row">
                        <Button kind="main" disabled={send.isPending} onClick={() => answer(c.id, true)}>Approve</Button>
                        <Button disabled={send.isPending} onClick={() => answer(c.id, false)}>Reject</Button>
                      </div>
                    ) : <Badge tone="amber">Waiting for another person</Badge>}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <Problem error={send.error} />
    </Panel>
  );
}
