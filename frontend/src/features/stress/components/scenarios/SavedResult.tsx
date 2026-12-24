/**
 * File:    src/features/stress/components/scenarios/SavedResult.tsx
 * Feature: stress
 * Moved:   from src/features/stress/scenarios/SavedResult.tsx. Only the imports changed.
 */
import { useSavedRun } from "@/api/stress/hooks";
import { Loaded, Notice } from "@/components/ui/Status";
import { dateTime } from "@/lib/format";
import { PaymentTable } from "../test/ResultTable";

/** An old result with the data it used. CLEM works it out again each time it is opened. */
export function SavedResult({ id }: { id: number }) {
  return (
    <Loaded query={useSavedRun(id)}>
      {(run) => (
        <div className="stack">
          <p className="small soft">{run.scenario.name}, version {run.scenario.version}. Run by {run.run_by} on {dateTime(run.run_at)}, with the data of {dateTime(run.result.now)}.</p>
          <Notice tone={run.same ? "green" : "red"}>{run.same ? "CLEM worked this out again from the saved data and got the same result." : "The saved data now gives a different result. Please tell the team that looks after CLEM."}</Notice>
          <p><strong>{run.result.headline}</strong></p>
          <PaymentTable result={run.result} />
          <details>
            <summary>See the saved data</summary>
            <pre className="facts">{JSON.stringify(run.picture, null, 2)}</pre>
          </details>
        </div>
      )}
    </Loaded>
  );
}
