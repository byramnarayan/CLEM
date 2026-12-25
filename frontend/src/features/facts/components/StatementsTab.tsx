/**
 * File:    src/features/facts/components/StatementsTab.tsx
 * Feature: facts
 * Purpose: Does each bank statement add up? A senior can say that they checked a wrong one with the bank.
 */
import { useState } from "react";
import { useSend } from "@/api/core/useSend";
import { useStatements } from "@/api/feeds/hooks";
import { feedsApi } from "@/api/feeds/requests";
import type { StatementRow } from "@/api/feeds/types";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Empty, Loaded, Problem } from "@/components/ui/Status";
import { exactMoney } from "@/lib/format";
import { STATEMENT_WORDS } from "../services/words";

export function StatementsTab() {
  const query = useStatements();
  const [asked, setAsked] = useState<StatementRow | null>(null);
  return (
    <Loaded query={query}>
      {({ statements, may_answer: may }) => statements.length === 0
        ? <Empty>No statement with balances has arrived yet. Load a camt.053 or an MT940 file.</Empty>
        : (
          <div className="stack">
            <p className="soft">Opening balance and entries must give the closing balance. A wrong one blocks "Wait and accept the risk". CLEM never corrects a balance by itself.</p>
            <div className="scroll-x">
              <table>
                <thead><tr><th>Account</th><th>Statement</th><th className="number">Opening</th><th className="number">Entries</th><th className="number">Closing</th><th className="number">Difference</th><th>Result</th></tr></thead>
                <tbody>
                  {statements.map((s) => {
                    const [word, tone] = STATEMENT_WORDS[s.state];
                    const amount = (value: number | null) => (value === null ? "Not given" : exactMoney(value, s.currency));
                    return (
                      <tr key={s.id}>
                        <td><strong>{s.account}</strong></td>
                        <td>{s.number}<div className="small soft">{s.business_date}{s.pages > 1 && `, ${s.pages} pages`}</div></td>
                        <td className="number">{amount(s.opening)}</td><td className="number">{amount(s.entries_total)}</td>
                        <td className="number">{amount(s.closing)}</td><td className="number">{s.difference === null ? "" : amount(s.difference)}</td>
                        <td>
                          <Badge tone={tone}>{word}</Badge><div className="small">{s.reason}</div>
                          {s.answered_by ? <div className="small soft">{s.answered_by} checked it with the bank: {s.answer_reason}</div>
                            : s.state === "failed" && (may ? <Button kind="link" onClick={() => setAsked(s)}>Checked with the bank</Button>
                              : <div className="small soft">The on-call senior can answer.</div>)}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            {asked && <Checked statement={asked} onClose={() => setAsked(null)} />}
          </div>
        )}
    </Loaded>
  );
}

function Checked({ statement: s, onClose }: { statement: StatementRow; onClose: () => void }) {
  const [reason, setReason] = useState("");
  const send = useSend(onClose);
  return (
    <Dialog title={`Statement ${s.number}`} onClose={onClose}>
      <form className="stack" onSubmit={(e) => { e.preventDefault(); send.mutate(() => feedsApi.answerStatement(s.id, reason)); }}>
        <p>{s.reason}</p>
        <p className="soft">After your answer, "Wait and accept the risk" is possible again for {s.account}. The balance does not change.</p>
        <label>What did the bank say?<textarea rows={3} value={reason} onChange={(e) => setReason(e.target.value)} required minLength={3} maxLength={400} /></label>
        <Problem error={send.error} />
        <div><Button type="submit" kind="main" disabled={send.isPending}>Save</Button></div>
      </form>
    </Dialog>
  );
}
