/**
 * File:    src/features/settings/components/SettingsPage.tsx
 * Feature: settings
 * Moved:   from src/features/settings/SettingsPage.tsx. Only the imports changed.
 */
"use client";

import { useState } from "react";
import { useSettings } from "@/api/settings/hooks";
import type { SettingView } from "@/api/settings/types";
import { useMe } from "@/auth/AuthContext";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Loaded } from "@/components/ui/Status";
import { money } from "@/lib/format";
import { ChangeForm } from "./ChangeForm";
import { ChangeList } from "./ChangeList";

export function show(value: number | null, unit: string): string {
  if (value === null) return "Not set";
  if (unit === "money") return money(value);
  if (unit === "yes or no") return value >= 1 ? "Yes" : "No";
  return `${value} ${unit === "% a year" ? "% a year" : unit}`.replace(" %", "%");
}

export function SettingsPage() {
  const query = useSettings();
  const may = useMe().may.includes("change_setting");
  const [editing, setEditing] = useState<SettingView | null>(null);
  return (
    <Loaded query={query}>
      {(data) => (
        <div className="stack">
          <div>
            <h1>Costs, limits and times</h1>
            <p className="soft">Every card uses these numbers. One person asks for a change, and a different person approves it.</p>
          </div>
          <ChangeList data={data} />
          <Panel>
            <div className="scroll-x">
              <table>
                <thead><tr><th>Setting</th><th className="number">Value</th><th>Last change</th><th><span className="hidden">Change</span></th></tr></thead>
                <tbody>
                  {data.settings.map((s) => (
                    <tr key={s.key}>
                      <td><strong>{s.label}</strong><div className="small soft">{s.help}</div></td>
                      <td className="number">{show(s.value, s.unit)}</td>
                      <td className="small">{s.version > 1 ? `Version ${s.version}, by ${s.set_by} and ${s.approved_by}` : "First value"}</td>
                      <td>{may && <Button onClick={() => setEditing(s)}>Change</Button>}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </Panel>
          {editing && <ChangeForm setting={editing} onClose={() => setEditing(null)} />}
        </div>
      )}
    </Loaded>
  );
}
