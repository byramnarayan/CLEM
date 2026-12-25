/**
 * File:    src/features/settings/components/reference/History.tsx
 * Feature: settings
 * Purpose: Every version of every account, bank and other name, with the two people. Nothing here can be changed.
 */
import type { ReferenceChange } from "@/api/settings/types";
import { Badge } from "@/components/ui/Badge";
import { dateTime } from "@/lib/format";
import { differences, ONE, recordName } from "../../services/reference";

export function History({ changes }: { changes: ReferenceChange[] }) {
  if (!changes.length) return null;
  return (
    <details>
      <summary>Earlier versions and answers ({changes.length})</summary>
      <div className="scroll-x">
        <table>
          <thead><tr><th>What</th><th>Loaded by</th><th>Answer</th></tr></thead>
          <tbody>
            {changes.map((c) => (
              <tr key={c.id}>
                <td><strong>{recordName(c.kind, c.new)}</strong><div className="small soft">{ONE[c.kind]}, version {c.version}</div>
                  {c.old && <div className="small">{differences(c).join(". ")}</div>}</td>
                <td>{c.loaded_by}<div className="small soft">{dateTime(c.loaded_at)}{c.file && `, ${c.file}`}</div></td>
                <td><Badge tone={c.status === "approved" ? "green" : "grey"}>{c.status === "approved" ? "Approved" : "Rejected"} by {c.answered_by}</Badge>
                  <div className="small soft">{c.answered_at && dateTime(c.answered_at)}{c.reason && `: ${c.reason}`}</div></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </details>
  );
}
