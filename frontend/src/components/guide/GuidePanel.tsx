import { useState } from "react";
import { useCase } from "@/api/cases/hooks";
import { useDemo } from "@/api/demo/hooks";
import { Button } from "@/components/ui/Button";
import { Notice, Problem } from "@/components/ui/Status";
import { STEPS } from "./steps";
import { TWO_LATE_STEPS } from "./twoLate";
import { useGuide } from "./useGuide";
import "./guide.css";

const EXPLAIN_STEP = 4;

const STORIES = {
  one: { name: "One late receipt", steps: STEPS, end: "That is the whole story: test the day, find the problem, explain it, decide together, and check the result." },
  two: { name: "Two late receipts", steps: TWO_LATE_STEPS, end: "That is the whole story: one plan for two late receipts, one decision, and only money that we expected is counted." },
};

/** A few steps for a person who is new to banking. One sentence and one button at a time. */
export function GuidePanel({ onClose }: { onClose: () => void }) {
  const [story, setStory] = useState<keyof typeof STORIES>("one");
  const { steps, end } = STORIES[story];
  const guide = useGuide(steps);
  const { done, busy, next } = guide;
  const demo = useDemo();
  const off = demo.data?.can_reset === false; // the guide starts the day again, and that needs demo mode
  return (
    <aside className="drawer" aria-label="Guided demo">
      <div className="stack">
        <div className="row between"><h2>Guided demo</h2><Button kind="link" onClick={onClose}>Close</Button></div>
        <p className="small soft">All banks and amounts are made up.{done.length === 0 && " The guide starts the demo day again, so today's cases are cleared."}</p>
        <div className="row" role="group" aria-label="Story">
          {(Object.keys(STORIES) as (keyof typeof STORIES)[]).map((id) => (
            <Button key={id} aria-pressed={story === id} disabled={busy} onClick={() => { if (story !== id) { setStory(id); guide.clear(); } }}>{STORIES[id].name}</Button>
          ))}
        </div>
        <ol className="guide-steps">
          {steps.map((step, i) => (
            <li key={step.title} className={i < done.length ? "guide-done" : ""} aria-current={i === done.length - 1 ? "step" : undefined}>
              <strong>{step.title}</strong>
              {done[i] && <p>{done[i].sentence}</p>}
              {story === "one" && i === EXPLAIN_STEP - 1 && done.length === EXPLAIN_STEP && <WhoExplained caseId={done[i].caseId!} />}
            </li>
          ))}
        </ol>
        <Problem error={guide.error} />
        <p className="small soft" role="status">{busy ? "CLEM is working. This can take a few seconds." : " "}</p>
        {off && <Notice tone="amber">The guide works only in demo mode.</Notice>}
        <div className="row">
          {next && <Button kind="main" disabled={busy || off} onClick={guide.runNext}>{guide.error ? "Try again" : next.button}</Button>}
          {(done.length > 0 || guide.error) && <Button disabled={busy || off} onClick={guide.startAgain}>Start again</Button>}
        </div>
        {!next && <p className="small">{end}</p>}
      </div>
    </aside>
  );
}

/** Says honestly whether AI or the fixed template wrote the explanation. */
function WhoExplained({ caseId }: { caseId: number }) {
  const { data } = useCase(caseId);
  if (!data) return null;
  if (data.investigating || !data.investigation) return <p className="small soft">The AI is still reading the records. You can go on.</p>;
  const { mode, note } = data.investigation;
  return <p className="small soft">{mode === "agent" ? "AI wrote the explanation, and CLEM checked every claim." : note}</p>;
}
