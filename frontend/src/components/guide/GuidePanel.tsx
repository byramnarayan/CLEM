import { useCase } from "@/api/cases/hooks";
import { useDemo } from "@/api/demo/hooks";
import { Button } from "@/components/ui/Button";
import { Notice, Problem } from "@/components/ui/Status";
import { STEPS } from "./steps";
import { useGuide } from "./useGuide";
import "./guide.css";

const EXPLAIN_STEP = 4;

/** Six steps for a person who is new to banking. One sentence and one button at a time. */
export function GuidePanel({ onClose }: { onClose: () => void }) {
  const guide = useGuide();
  const { done, busy, next } = guide;
  const demo = useDemo();
  const off = demo.data?.can_reset === false; // the guide starts the day again, and that needs demo mode
  return (
    <aside className="drawer" aria-label="Guided demo">
      <div className="stack">
        <div className="row between"><h2>Guided demo</h2><Button kind="link" onClick={onClose}>Close</Button></div>
        <p className="small soft">All banks and amounts are made up.{done.length === 0 && " The guide starts the demo day again, so today's cases are cleared."}</p>
        <ol className="guide-steps">
          {STEPS.map((step, i) => (
            <li key={step.title} className={i < done.length ? "guide-done" : ""} aria-current={i === done.length - 1 ? "step" : undefined}>
              <strong>{step.title}</strong>
              {done[i] && <p>{done[i].sentence}</p>}
              {i === EXPLAIN_STEP - 1 && done.length === EXPLAIN_STEP && <WhoExplained caseId={done[i].caseId!} />}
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
        {!next && <p className="small">That is the whole story: test the day, find the problem, explain it, decide together, and check the result.</p>}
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
