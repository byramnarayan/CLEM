/**
 * File:    src/features/stress/components/test/ResultTable.tsx
 * Feature: stress
 * Moved:   from src/features/stress/test/ResultTable.tsx. Only the imports changed.
 */
import type { StressResult } from "@/api/stress/types";
import { Badge } from "@/components/ui/Badge";
import { Panel } from "@/components/ui/Panel";
import { Notice } from "@/components/ui/Status";
import { time } from "@/lib/format";
import { ANSWERS, clear } from "../../services/words";

/** Every payment that is left today, in time order. */
export function ResultTable({ result, tested, now }: { result: StressResult; tested: boolean; now: string }) {
  const good = result.payments.length > 0 && result.payments.every((p) => p.answer === "pays");
  return (
    <Panel title={tested ? "Result of the test" : "Today, without any problem"} side={<span className="small soft">With the data of {time(result.now)}</span>}>
      <div className="stack" role="status">
        <Notice tone={good ? "green" : result.payments.length ? "red" : "blue"}><strong>{result.headline}</strong></Notice>
        {tested && result.now !== now && <Notice tone="amber">The day has moved on since this test. Test it again to use the newest data.</Notice>}
        {result.notes.map((n) => <Notice key={n} tone="amber">{n}</Notice>)}
        {result.payments.length > 0 && <PaymentTable result={result} />}
      </div>
    </Panel>
  );
}

export function PaymentTable({ result }: { result: StressResult }) {
  return (
    <div className="scroll-x">
      <table>
        <thead><tr><th>Time</th><th>Payment</th><th className="number">Amount</th><th>Result</th><th className="number">Short by</th></tr></thead>
        <tbody>
          {result.payments.map((p) => {
            const [words, tone] = ANSWERS[p.answer];
            return (
              <tr key={p.id} className={`stress-${p.answer}`}>
                <td>{time(p.due_at)}</td>
                <td><strong>{p.reference}</strong> <span className="small soft">{p.kind === "funding" ? "Our own transfer" : p.kind} to {p.party}, from {p.account}{p.fixed && ". Fixed deadline"}</span></td>
                <td className="number">{clear(p.amount, p.currency)}</td>
                <td><Badge tone={tone}>{words}</Badge>{p.already && <div className="small">Already failing now</div>}</td>
                <td className="number">{p.short > 0 ? clear(p.short, p.currency) : "None"}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}
