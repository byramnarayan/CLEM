/**
 * File:    src/features/stress/components/scenarios/ScenarioList.tsx
 * Feature: stress
 * Moved:   from src/features/stress/scenarios/ScenarioList.tsx. Only the imports changed.
 */
import { useState } from "react";
import { useSend } from "@/api/core/useSend";
import { stressApi } from "@/api/stress/requests";
import type { Scenario, ScenarioVersion, StressView, Tested } from "@/api/stress/types";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Panel } from "@/components/ui/Panel";
import { Empty, Problem } from "@/components/ui/Status";
import { date, dateTime } from "@/lib/format";
import { problemWords } from "../../services/words";
import { SavedResult } from "./SavedResult";

interface Props {
  rows: Scenario[]; canSave: boolean; empty: boolean; view: StressView;
  onRun: (tested: Tested) => void; onChange: (scenario: Scenario) => void;
}

/** Everyone can run a saved scenario. Only a treasurer or the on-call senior can save one. */
export function ScenarioList({ rows, canSave, empty, view, onRun, onChange }: Props) {
  const [opened, setOpened] = useState<number | null>(null);
  const run = useSend<Tested>((tested) => { onRun(tested); window.scrollTo({ top: 0, behavior: "smooth" }); });
  const start = (id: number) => run.mutate(() => stressApi.runVersion(id));
  return (
    <Panel title="Saved scenarios">
      {rows.length === 0 && <Empty>{canSave ? "Nothing is saved yet. Choose problems above, then save them to test them again on another day." : "Nothing is saved yet. A treasurer or the on-call senior can save a scenario."}</Empty>}
      <Problem error={run.error} />
      <ul className="stress-list">
        {rows.map((s) => (
          <li key={s.number}>
            <div className="row between">
              <div className="row"><strong>{s.name}</strong><Badge>Version {s.version}</Badge>{s.review_due && <Badge tone="amber">Review due</Badge>}</div>
              <div className="row">
                <Button disabled={run.isPending || empty} onClick={() => start(s.id)}>Run</Button>
                {canSave && !empty && <Button kind="link" onClick={() => { onChange(s); window.scrollTo({ top: 0, behavior: "smooth" }); }}>Change</Button>}
              </div>
            </div>
            <p>{problemWords(s.problems, view)}.</p>
            <About version={s} onOpen={setOpened} />
            {s.versions.length > 1 && (
              <details className="stress-versions">
                <summary>Older versions ({s.versions.length - 1})</summary>
                <ul>
                  {s.versions.slice(1).map((v) => (
                    <li key={v.id}>
                      <strong>Version {v.version}: {v.name}</strong> <Button kind="link" disabled={run.isPending || empty} onClick={() => start(v.id)}>Run</Button>
                      <div>{problemWords(v.problems, view)}.</div>
                      <About version={v} onOpen={setOpened} />
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </li>
        ))}
      </ul>
      {opened !== null && <Dialog title="Saved result" onClose={() => setOpened(null)}><SavedResult id={opened} /></Dialog>}
    </Panel>
  );
}

function About({ version: v, onOpen }: { version: ScenarioVersion; onOpen: (run: number) => void }) {
  return (
    <>
      <p className="small soft">Reason: {v.reason.replace(/[.\s]+$/, "")}. Saved by {v.saved_by} on {dateTime(v.saved_at)}. Review on {date(v.review_on)}.</p>
      {v.runs.length > 0 && (
        <details className="stress-versions">
          <summary>Saved results ({v.runs.length})</summary>
          <ul>
            {v.runs.map((r) => (
              <li key={r.id}>{dateTime(r.run_at)}, {r.run_by}: {r.headline} <Button kind="link" onClick={() => onOpen(r.id)}>Open and check</Button></li>
            ))}
          </ul>
        </details>
      )}
    </>
  );
}
