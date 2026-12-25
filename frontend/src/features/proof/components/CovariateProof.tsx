/**
 * File:    src/features/proof/components/CovariateProof.tsx
 * Feature: proof
 * Purpose: Does the forecast get better when it knows more about the day? The test of each account, and who decided.
 */
import { useState } from "react";
import { useSend } from "@/api/core/useSend";
import { useCovariates } from "@/api/proof/hooks";
import { proofApi } from "@/api/proof/requests";
import type { CovariateAccount, CovariateView } from "@/api/proof/types";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Empty, Loaded, Notice, Problem } from "@/components/ui/Status";
import { date, percent } from "@/lib/format";
import { readDays } from "../services/words";

export function CovariateProof() {
  return (
    <Panel title="Forecast that knows more about the day">
      <Loaded query={useCovariates()}>
        {(data) => (
          <div className="stack">
            <p className="soft">Chronos can also know the {data.knows.join(", ")}. This is off until a test on real past days of the account shows that it helps, the model owner asks for it, and a senior approves.</p>
            {!data.chronos && <Notice tone="amber">Chronos is not running, so no test can start. {data.problem}</Notice>}
            <PayDays data={data} />
            {data.accounts.length === 0 && <Empty>There is no account yet.</Empty>}
            {data.accounts.map((a) => <Account key={a.id} account={a} data={data} />)}
          </div>
        )}
      </Loaded>
    </Panel>
  );
}

function PayDays({ data }: { data: CovariateView }) {
  const [text, setText] = useState(data.pay_days.join(", "));
  const send = useSend();
  const days = readDays(text);
  if (!data.may_set_days) return <p className="small soft">Paydays: {data.pay_days.join(", ") || "none set. A senior can set them"}.</p>;
  return (
    <div className="row">
      <label>Paydays, as days of the month<input type="text" value={text} placeholder="15, 31" onChange={(e) => setText(e.target.value)} /></label>
      <Button disabled={!days || send.isPending} onClick={() => days && send.mutate(() => proofApi.setPayDays(days))}>Save</Button>
      <Problem error={send.error} />
    </div>
  );
}

const MODELS = [["simple", "Simple average"], ["plain", "Chronos as today"], ["extra", "Chronos that knows more"]] as const;

function Account({ account: a, data }: { account: CovariateAccount; data: CovariateView }) {
  const [reason, setReason] = useState("");
  const send = useSend(() => setReason(""));
  const test = a.test, run = (request: () => Promise<unknown>) => send.mutate(request);
  const ends = a.may_answer || a.on && data.may_test;
  return (
    <section className="stack">
      <div className="row between">
        <h3>{a.name} <Badge tone={a.on ? "green" : "grey"}>{a.on ? "On" : "Off"}</Badge></h3>
        {data.may_test && <Button disabled={!data.chronos || data.running !== null || send.isPending} onClick={() => run(() => proofApi.testCovariates(a.id))}>{data.running === "covariates" ? "A test is running…" : "Run the test"}</Button>}
      </div>
      <p className="small soft">{a.real_days} real past days. The test needs {data.needs.days}. Made-up days do not count.</p>
      {a.warning && <Notice tone="red">The newest test does not pass any more. The model owner should turn it off.</Notice>}
      {test?.models && (
        <div className="scroll-x">
          <table>
            <thead><tr><th>Test of {date(test.at)}</th><th className="number">Error (lower is better)</th><th className="number">On special days</th><th className="number">Inside the range</th></tr></thead>
            <tbody>{MODELS.map(([key, name]) => {
              const m = test.models![key];
              return <tr key={key}><td>{name}</td><td className="number">{m.loss?.toLocaleString("en-US") ?? "–"}</td><td className="number">{m.special_loss?.toLocaleString("en-US") ?? "–"}</td><td className="number">{m.inside === null ? "–" : percent(m.inside)}</td></tr>;
            })}</tbody>
          </table>
        </div>
      )}
      {test?.lacks && test.lacks.length > 0 && <div className="small"><strong>It cannot be turned on yet.</strong><ul>{test.lacks.map((t) => <li key={t}>{t}</li>)}</ul></div>}
      {test?.passed && <p className="small"><Badge tone="green">Passed</Badge> Every rule is met.</p>}
      {test?.status === "failed" && <p className="small">{test.note}</p>}
      {a.asked_by && <p className="small">{a.asked_by} asked to turn it on. A senior must answer.</p>}
      {ends && <label>Reason<input type="text" maxLength={400} value={reason} onChange={(e) => setReason(e.target.value)} /></label>}
      <div className="row">
        {a.may_ask && <Button kind="main" disabled={send.isPending} onClick={() => run(() => proofApi.askCovariates(a.id, true, reason))}>Ask a senior to turn it on</Button>}
        {a.may_answer && <Button kind="main" disabled={send.isPending} onClick={() => run(() => proofApi.answerCovariates(a.id, true, reason))}>Approve</Button>}
        {a.may_answer && <Button disabled={send.isPending || !reason.trim()} onClick={() => run(() => proofApi.answerCovariates(a.id, false, reason))}>Reject</Button>}
        {a.on && data.may_test && <Button disabled={send.isPending || !reason.trim()} onClick={() => run(() => proofApi.askCovariates(a.id, false, reason))}>Turn it off</Button>}
      </div>
      <Problem error={send.error} />
    </section>
  );
}
