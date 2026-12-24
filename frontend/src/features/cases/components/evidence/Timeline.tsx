/**
 * File:    src/features/cases/components/evidence/Timeline.tsx
 * Feature: cases
 * Moved:   from src/features/case/evidence/Timeline.tsx. Only the imports changed.
 */
import type { CaseDetail } from "@/api/cases/types";
import { Panel } from "@/components/ui/Panel";
import { time } from "@/lib/format";
import "./evidence.css";

/** Every step, with its time, person and records. Lines are never changed. */
export function Timeline({ data: c }: { data: CaseDetail }) {
  return (
    <Panel title="History">
      <ol className="timeline">
        {[...c.timeline].reverse().map((e) => (
          <li key={e.id}>
            <span className="timeline-time">{time(e.at)}</span>
            <div>
              {e.text}
              <div className="small soft">{e.by}{e.evidence.length > 0 && `. Records: ${e.evidence.join(", ")}`}</div>
            </div>
          </li>
        ))}
      </ol>
    </Panel>
  );
}
