/**
 * File:    src/features/settings/components/SettingsPage.tsx
 * Feature: settings
 * Moved:   from src/features/settings/SettingsPage.tsx. Only the imports changed.
 */
"use client";

import { useState } from "react";
import { usePeopleList } from "@/api/auth/hooks";
import { useReference, useSettings } from "@/api/settings/hooks";
import type { SettingView } from "@/api/settings/types";
import { useMe } from "@/auth/AuthContext";
import { Button } from "@/components/ui/Button";
import { Panel } from "@/components/ui/Panel";
import { Loaded } from "@/components/ui/Status";
import { Tabs } from "@/components/ui/Tabs";
import { useAddress } from "@/lib/useAddress";
import { show } from "../services/values";
import { ChangeForm } from "./ChangeForm";
import { ChangeList } from "./ChangeList";
import { PeoplePart } from "./people/PeoplePart";
import { ReferencePart } from "./reference/ReferencePart";

export function SettingsPage() {
  const { params, set } = useAddress();
  const waiting = useReference().data?.changes.filter((c) => c.status === "pending").length ?? 0;
  const sees = useMe().may.includes("approve_people");
  const asked = usePeopleList(sees).data?.changes.filter((c) => c.status === "pending").length;
  return (
    <div className="stack">
      <h1>Settings</h1>
      <Tabs label="Settings" chosen={params.get("part") ?? "costs"} onChoose={(part) => set({ part })} tabs={[
        { id: "costs", name: "Costs, limits and times", content: <Costs /> },
        { id: "reference", name: "Banks and accounts", alert: waiting ? String(waiting) : undefined, content: <ReferencePart /> },
        ...(sees ? [{ id: "people", name: "People", alert: asked ? String(asked) : undefined, content: <PeoplePart /> }] : []),
      ]} />
    </div>
  );
}

function Costs() {
  const query = useSettings();
  const may = useMe().may.includes("change_setting");
  const [editing, setEditing] = useState<SettingView | null>(null);
  return (
    <Loaded query={query}>
      {(data) => (
        <div className="stack">
          <p className="soft">Every card uses these numbers. One person asks for a change, and a different person approves it.</p>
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
