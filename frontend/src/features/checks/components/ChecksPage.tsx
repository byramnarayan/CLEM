/**
 * File:    src/features/checks/components/ChecksPage.tsx
 * Feature: checks
 * Moved:   from src/features/checks/ChecksPage.tsx. Only the imports changed.
 */
"use client";

import { useChecks } from "@/api/checks/hooks";
import type { CheckAnswer } from "@/api/checks/types";
import { Badge, type Tone } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Loaded, Problem } from "@/components/ui/Status";
import { dateTime, time } from "@/lib/format";
import "./checks.css";

const STATES: Record<CheckAnswer["state"], [string, Tone]> = {
  pass: ["Pass", "green"], fail: ["Fail", "red"], not_checked: ["Not checked", "amber"],
};

/** CLEM checks its own records. A check that cannot run says "Not checked", never "Pass". */
export function ChecksPage() {
  const query = useChecks();
  return (
    <Loaded query={query}>
      {({ checks, now }) => (
        <div className="stack">
          <div className="row between">
            <div>
              <h1>{headline(checks)}</h1>
              <p className="soft">CLEM checks its own records each time this page opens.{now && ` The demo clock says ${time(now)}.`}</p>
            </div>
            <Button disabled={query.isFetching} onClick={() => void query.refetch()}>{query.isFetching ? "Checking…" : "Check again"}</Button>
          </div>
          <Problem error={query.error} />
          <Panel>
            <ul className="check-list">
              {checks.map((c) => {
                const [words, tone] = STATES[c.state];
                return (
                  <li key={c.key}>
                    <Badge tone={tone}>{words}</Badge>
                    <div>
                      <strong>{c.name}</strong>
                      <p>{c.why}</p>
                      {c.records.map((r) => <p key={r} className="check-wrong">{r}</p>)}
                      {c.not_seen.map((r) => <p key={r} className="small">Not checked: {r}</p>)}
                      <p className="small soft">{c.looked_at && `Looked at: ${c.looked_at}. `}Checked on {dateTime(c.checked_at)}.</p>
                    </div>
                  </li>
                );
              })}
            </ul>
          </Panel>
        </div>
      )}
    </Loaded>
  );
}

export function headline(checks: CheckAnswer[]): string {
  const count = (state: CheckAnswer["state"]) => checks.filter((c) => c.state === state).length;
  if (count("fail")) return `${count("fail")} of ${checks.length} checks failed`;
  if (count("not_checked")) return `${count("not_checked")} of ${checks.length} checks could not be finished`;
  return `All ${checks.length} checks pass`;
}
