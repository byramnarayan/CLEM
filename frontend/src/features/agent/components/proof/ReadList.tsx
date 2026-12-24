/**
 * File:    src/features/agent/components/proof/ReadList.tsx
 * Feature: agent
 * Moved:   from src/features/case/agent/proof/ReadList.tsx. Only the imports changed.
 */
import type { Investigation } from "@/api/cases/types";
import { Badge } from "@/components/ui/Badge";
import { RecordChip } from "./RecordChip";
import { TOOL_NAMES } from "../../services/words";

/** Every read, in order, and who chose it. */
export function ReadList({ found }: { found: Investigation }) {
  return (
    <ol className="reads">
      {found.tool_calls.map((call, i) => (
        <li key={i}>
          <div className="row">
            <strong>{TOOL_NAMES[call.tool] ?? call.tool}</strong>
            {call.chosen_by && (
              <Badge tone={call.chosen_by === "model" ? "teal" : "grey"}>{call.chosen_by === "model" ? "Chosen by the AI" : "Always read first"}</Badge>
            )}
          </div>
          <div>
            {call.records.length === 0 ? <span className="small soft">Nothing was found.</span>
              : call.records.map((id) => <RecordChip key={id} id={id} records={found.records} />)}
          </div>
        </li>
      ))}
    </ol>
  );
}
