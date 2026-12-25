/**
 * File:    src/features/facts/components/FeedsPage.tsx
 * Feature: facts
 * Moved:   from src/features/feeds/FeedsPage.tsx. Only the imports changed.
 */
"use client";

import { useFeeds } from "@/api/feeds/hooks";
import { useMe } from "@/auth/AuthContext";
import { Badge } from "@/components/ui/Badge";
import { Panel } from "@/components/ui/Panel";
import { Loaded } from "@/components/ui/Status";
import { minutesBetween, time } from "@/lib/format";
import { BankFileForm } from "./BankFileForm";
import { HeldEntries } from "./HeldEntries";
import { UploadPanel } from "./upload/UploadPanel";

export function FeedsPage() {
  const query = useFeeds();
  const me = useMe();
  return (
    <Loaded query={query}>
      {({ feeds, held, now }) => (
        <div className="stack">
          <h1>{feeds.every((f) => f.state === "healthy") ? "Every bank feed is working" : "A bank feed is silent"}</h1>
          <Panel>
            <p className="soft">When a feed is silent, CLEM cannot see arrivals. It then never tells you to wait.</p>
            <div className="scroll-x">
              <table>
                <thead><tr><th>Feed</th><th>Accounts</th><th>Last signal</th><th>Limit</th><th>State</th></tr></thead>
                <tbody>
                  {feeds.map((f) => (
                    <tr key={f.id}>
                      <td><strong>{f.name}</strong></td>
                      <td>{f.accounts.join(", ")}</td>
                      <td>{time(f.last_signal)} <span className="small soft">({Math.max(0, minutesBetween(f.last_signal, now))} min ago)</span></td>
                      <td>{f.limit_minutes} min</td>
                      <td><Badge tone={f.state === "healthy" ? "green" : "red"}>{f.state === "healthy" ? "Working" : "Silent"}</Badge></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
          {held.length > 0 && <HeldEntries entries={held} />}
          {me.may.includes("load_files") && <><UploadPanel /><BankFileForm /></>}
        </div>
      )}
    </Loaded>
  );
}
