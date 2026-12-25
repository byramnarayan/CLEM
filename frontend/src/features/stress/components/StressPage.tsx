/**
 * File:    src/features/stress/components/StressPage.tsx
 * Feature: stress
 * Moved:   from src/features/stress/StressPage.tsx. Only the imports changed.
 */
"use client";

import { useEffect, useState } from "react";
import { useStress, useTry } from "@/api/stress/hooks";
import { NO_PROBLEMS } from "@/api/stress/requests";
import type { Problems, Scenario, StressView, Tested } from "@/api/stress/types";
import { HowCalculated } from "@/components/explain/HowCalculated";
import { Panel } from "@/components/ui/Panel";
import { Empty, Loaded, Notice } from "@/components/ui/Status";
import { PlanLines } from "./PlanLines";
import { ScenarioList } from "./scenarios/ScenarioList";
import { SmallestList } from "./smallest/SmallestList";
import { ProblemPicker } from "./test/ProblemPicker";
import { ResultTable } from "./test/ResultTable";
import "./stress.css";

/** Test a bad day before it happens. Nothing on this page changes a case, a payment or an approval. */
export function StressPage({ late }: { late: string | null }) {
  const query = useStress();
  return <Loaded query={query}>{(view) => <StressTest view={view} late={late} />}</Loaded>;
}

/** `late`: the guided demo opens the page with one late receipt. */
function StressTest({ view, late }: { view: StressView; late: string | null }) {
  const [problems, setProblems] = useState<Problems>(late ? { ...NO_PROBLEMS, late_receipts: [late] } : NO_PROBLEMS);
  const [shown, setShown] = useState<Tested | null>(null);
  const [changing, setChanging] = useState<Scenario | null>(null);
  const test = useTry();
  const { mutate } = test;
  useEffect(() => {
    if (late) mutate({ ...NO_PROBLEMS, late_receipts: [late] }, { onSuccess: setShown });
  }, [late, mutate]);

  function choose(next: Problems) {
    setProblems(next);
    setShown(null); // an old result must never stand beside new problems
    test.reset();
  }
  const empty = view.today.payments.length === 0;
  return (
    <div className="stack">
      <div>
        <h1>Stress the day</h1>
        <p className="soft">What happens to today's payments if something goes wrong?</p>
      </div>
      <Notice tone="blue"><strong>This is a test, not a prediction.</strong> It uses planned cash only. It never changes a case, a payment or an approval.</Notice>
      {empty ? <Panel><Empty>{view.today.headline}</Empty></Panel> : (
        <>
          <div className="stress-split">
            <ProblemPicker view={view} problems={problems} busy={test.isPending} error={test.error} changing={changing}
              onChoose={choose} onSaved={() => setChanging(null)}
              onRun={() => test.mutate(problems, { onSuccess: setShown })}
              onClear={() => { choose(NO_PROBLEMS); setChanging(null); }} />
            <ResultTable result={shown?.result ?? view.today} tested={shown !== null} now={view.now} />
          </div>
          <SmallestList rows={view.smallest} share={view.realistic_share} />
        </>
      )}
      <PlanLines rows={view.plans} />
      <ScenarioList rows={view.scenarios} canSave={view.can_save} empty={empty} view={view}
        onRun={(tested) => { setProblems(tested.problems); setShown(tested); setChanging(null); test.reset(); }}
        onChange={(scenario) => { choose(scenario.problems); setChanging(scenario); }} />
      <Panel><HowCalculated notes={view.explain} /></Panel>
    </div>
  );
}
