/**
 * File:    src/features/settings/components/ChangeForm.tsx
 * Feature: settings
 * Moved:   from src/features/settings/ChangeForm.tsx. Only the imports changed.
 */
import { type FormEvent, useState } from "react";
import { useSend } from "@/api/core/useSend";
import { settingsApi } from "@/api/settings/requests";
import type { SettingView } from "@/api/settings/types";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Problem } from "@/components/ui/Status";
import { asClock, fromClock } from "../services/values";

export function ChangeForm({ setting: s, onClose }: { setting: SettingView; onClose: () => void }) {
  const [value, setValue] = useState(String(s.value ?? ""));
  const [reason, setReason] = useState("");
  const send = useSend(onClose);
  function submit(event: FormEvent) {
    event.preventDefault();
    send.mutate(() => settingsApi.askChange({ key: s.key, value, reason }));
  }
  return (
    <Dialog title={s.label} onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        {s.unit === "yes or no" ? (
          <label>New value<select value={value} onChange={(e) => setValue(e.target.value)}><option value="1">Yes</option><option value="0">No</option></select></label>
        ) : s.unit === "time" ? (
          <label>New time<input type="time" min={asClock(s.low)} max={asClock(s.high)} value={value && asClock(Number(value))} onChange={(e) => setValue(fromClock(e.target.value))} required /></label>
        ) : (
          <label>New value ({s.unit})<input type="number" step="any" min={s.low} max={s.high} value={value} onChange={(e) => setValue(e.target.value)} required /></label>
        )}
        <label>Why?<input type="text" value={reason} onChange={(e) => setReason(e.target.value)} required minLength={3} /></label>
        <Problem error={send.error} />
        <div><Button type="submit" kind="main" disabled={send.isPending}>{send.isPending ? "Saving…" : "Ask for approval"}</Button></div>
      </form>
    </Dialog>
  );
}
