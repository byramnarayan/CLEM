/**
 * File:    src/features/stress/components/test/ProblemPicker.tsx
 * Feature: stress
 * Moved:   from src/features/stress/test/ProblemPicker.tsx. Only the imports changed.
 */
import { type FormEvent, useState } from "react";
import type { Problems, Scenario, StressView } from "@/api/stress/types";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Panel } from "@/components/ui/Panel";
import { Problem } from "@/components/ui/Status";
import { time } from "@/lib/format";
import { SaveForm } from "../scenarios/SaveForm";
import { clear, hasProblem } from "../../services/words";

interface Props {
  view: StressView; problems: Problems; busy: boolean; error: Error | null; changing: Scenario | null;
  onChoose: (next: Problems) => void; onRun: () => void; onClear: () => void; onSaved: () => void;
}

const flip = (list: string[], name: string) => (list.includes(name) ? list.filter((n) => n !== name) : [...list, name]);

/** Choose one or more problems. */
export function ProblemPicker({ view, problems, busy, error, changing, onChoose, onRun, onClear, onSaved }: Props) {
  const [saving, setSaving] = useState(false);
  const chosen = hasProblem(problems);
  function run(event: FormEvent) {
    event.preventDefault();
    onRun();
  }
  return (
    <Panel title={changing ? `Change "${changing.name}"` : "Test a bad day"}>
      <form className="stack" onSubmit={run} noValidate>
        <fieldset className="stress-choices">
          <legend>A receipt is late</legend>
          {view.receipts.length === 0 && <span className="small soft">No more receipts are expected today.</span>}
          {view.receipts.map((r) => (
            <label key={r.reference} className="stress-choice">
              <input type="checkbox" checked={problems.late_receipts.includes(r.reference)}
                onChange={() => onChoose({ ...problems, late_receipts: flip(problems.late_receipts, r.reference) })} />
              <span>{r.party}, {clear(r.amount, r.currency)} at {time(r.due_at)} <span className="soft">({r.reference}{r.late && ", already late"})</span></span>
            </label>
          ))}
        </fieldset>
        <label>
          Less cash on every account, in %
          <input className="stress-percent" type="number" step="any" inputMode="decimal" value={problems.less_cash} placeholder="0"
            onChange={(e) => onChoose({ ...problems, less_cash: e.target.value })} />
        </label>
        <fieldset className="stress-choices">
          <legend>A bank feed stops</legend>
          {view.feeds.map((f) => (
            <label key={f.code} className="stress-choice">
              <input type="checkbox" checked={problems.feeds_down.includes(f.code)}
                onChange={() => onChoose({ ...problems, feeds_down: flip(problems.feeds_down, f.code) })} />
              <span>{f.name} <span className="soft">({f.accounts.join(", ")}{!f.ok && ", silent now"})</span></span>
            </label>
          ))}
        </fieldset>
        <Problem error={error} />
        <div className="row">
          <Button type="submit" kind="main" disabled={busy}>{busy ? "Testing…" : "Test this day"}</Button>
          {view.can_save && <Button disabled={!chosen} onClick={() => setSaving(true)}>{changing ? "Save as a new version" : "Save as a scenario"}</Button>}
          {(chosen || changing) && <Button kind="link" onClick={onClear}>Clear</Button>}
        </div>
      </form>
      {saving && (
        <Dialog title={changing ? `New version of "${changing.name}"` : "Save as a scenario"} onClose={() => setSaving(false)}>
          <SaveForm problems={problems} changing={changing} view={view} onSaved={() => { setSaving(false); onSaved(); }} />
        </Dialog>
      )}
    </Panel>
  );
}
