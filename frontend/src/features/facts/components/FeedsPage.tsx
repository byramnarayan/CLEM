/**
 * File:    src/features/facts/components/FeedsPage.tsx
 * Feature: facts
 * Moved:   from src/features/feeds/FeedsPage.tsx. Only the imports changed.
 */
"use client";

import { useFeeds, useStatements, useWaitingRows } from "@/api/feeds/hooks";
import type { FeedView } from "@/api/feeds/types";
import { useMe } from "@/auth/AuthContext";
import { Badge } from "@/components/ui/Badge";
import { Loaded } from "@/components/ui/Status";
import { Tabs } from "@/components/ui/Tabs";
import { minutesBetween, time } from "@/lib/format";
import { needsAnswer } from "../services/words";
import { useAddress } from "@/lib/useAddress";
import { BankFileForm } from "./BankFileForm";
import { EntriesTab } from "./entries/EntriesTab";
import { QuarantineTab } from "./quarantine/QuarantineTab";
import { StatementsTab } from "./StatementsTab";
import { UploadPanel } from "./upload/UploadPanel";

export function FeedsPage() {
  const query = useFeeds();
  const me = useMe();
  const statements = useStatements();
  const waiting = useWaitingRows("state=waiting").data?.total ?? 0;
  const { params, set } = useAddress();
  return (
    <Loaded query={query}>
      {({ feeds, held, now }) => (
        <div className="stack">
          <h1>{feeds.every((f) => f.state === "healthy") ? "Every bank feed is working" : "A bank feed is silent"}</h1>
          <Tabs label="Bank feeds" chosen={params.get("tab") ?? "feeds"} onChoose={(tab) => set({ tab })} tabs={[
            { id: "feeds", name: "Feeds", content: <FeedTable feeds={feeds} now={now} /> },
            { id: "entries", name: "Entries", alert: needsAnswer(held, now), content: <EntriesTab /> },
            { id: "statements", name: "Statements", content: <StatementsTab />,
              alert: statements.data?.statements.some((s) => s.state === "failed" && !s.answered_by) ? "Failed" : undefined },
            { id: "quarantine", name: "Quarantine", alert: waiting ? String(waiting) : undefined, content: <QuarantineTab /> },
            ...(me.may.includes("load_files")
              ? [{ id: "load", name: "Load a file", content: <div className="stack"><BankFileForm /><UploadPanel /></div> }] : []),
          ]} />
        </div>
      )}
    </Loaded>
  );
}

function FeedTable({ feeds, now }: { feeds: FeedView[]; now: string }) {
  return (
    <>
      <p className="soft">When a feed is silent, CLEM cannot see arrivals. It then never tells you to wait.</p>
      <div className="scroll-x">
        <table>
          <thead><tr><th>Feed</th><th>Accounts</th><th>Last signal</th><th>Limit</th><th>State</th></tr></thead>
          <tbody>
            {feeds.map((f) => (
              <tr key={f.id}>
                <td><strong>{f.name}</strong></td>
                <td>{f.accounts.join(", ")}</td>
                {f.by_file ? <td colSpan={2} className="soft">There is no signal. CLEM knows only what you load.</td> : (
                  <>
                    <td>{time(f.last_signal)} <span className="small soft">({Math.max(0, minutesBetween(f.last_signal, now))} min ago)</span></td>
                    <td>{f.limit_minutes} min</td>
                  </>
                )}
                <td><Badge tone={f.by_file ? "grey" : f.state === "healthy" ? "green" : "red"}>{f.by_file ? "By file" : f.state === "healthy" ? "Working" : "Silent"}</Badge></td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </>
  );
}
