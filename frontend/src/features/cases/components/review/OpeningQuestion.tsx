/**
 * File:    src/features/cases/components/review/OpeningQuestion.tsx
 * Feature: cases
 * Purpose: Asks if held money is already in the opening balance, with both figures beside the question.
 */
import { casesApi } from "@/api/cases/requests";
import type { CaseDetail } from "@/api/cases/types";
import { useSend } from "@/api/core/useSend";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Problem } from "@/components/ui/Status";

const CHOICES = [["yes", "Yes"], ["no", "No"], ["not_sure", "Not sure"]] as const;

/** Every cent matters here, so the amounts are not shortened. */
const full = (value: number, currency: string) =>
  `${value.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })} ${currency}`;

export function OpeningQuestion({ data: c, ask }: { data: CaseDetail; ask: NonNullable<CaseDetail["opening_question"]> }) {
  const send = useSend();
  const { entry: e } = ask;
  const count = e.direction === "in" ? "add it" : "take it off";
  const words = { yes: `never ${count}`, no: `${count} once`, not_sure: "keep it held" };
  return (
    <Panel title={ask.question}>
      <div className="stack">
        <table>
          <tbody>
            <tr><th>Opening balance, {ask.account}</th><td className="number">{full(ask.opening_balance, e.currency)}</td></tr>
            <tr><th>{e.reference}, {e.direction === "in" ? "money in" : "money out"}</th><td className="number">{full(e.amount, e.currency)}</td></tr>
            <tr><th>Booked</th><td className="number">{e.booking_date}</td></tr>
            <tr><th>Can be used from</th><td className="number">{e.value_date}</td></tr>
          </tbody>
        </table>
        {c.can.answer_opening ? (
          <div className="row">
            {CHOICES.map(([answer, word]) => (
              <Button key={answer} disabled={send.isPending} onClick={() => send.mutate(() => casesApi.answerOpening(c.id, answer))}>
                {word}: {words[answer]}
              </Button>
            ))}
          </div>
        ) : <p className="soft">An analyst, a treasurer or the on-call senior can answer.</p>}
        <Problem error={send.error} />
      </div>
    </Panel>
  );
}
