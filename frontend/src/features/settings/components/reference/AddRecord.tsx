/**
 * File:    src/features/settings/components/reference/AddRecord.tsx
 * Feature: settings
 * Purpose: Add or change one account, bank, other name or payout. A senior must approve it, as with a file.
 */
import { type FormEvent, useState } from "react";
import { ApiError } from "@/api/core/errors";
import { useSend } from "@/api/core/useSend";
import { settingsApi } from "@/api/settings/requests";
import type { ReferenceKind, ReferenceRow, ReferenceView } from "@/api/settings/types";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Problem } from "@/components/ui/Status";
import { FIELDS, ONE } from "../../services/reference";

export function AddRecord({ kind, row, data, onClose }: { kind: ReferenceKind; row?: ReferenceRow; data: ReferenceView; onClose: () => void }) {
  const [values, setValues] = useState<Record<string, string>>(() => Object.fromEntries(FIELDS[kind].map((f) => {
    const usual = f.name === "currency" ? "USD" : f.choices?.[0] ?? "";
    return [f.name, row ? String(row.record[f.name] ?? "") : usual];
  })));
  const send = useSend(onClose);
  const wrong = send.error instanceof ApiError ? send.error.problems : [];
  const banks = data.banks.map((b) => String(b.record.name));
  function submit(event: FormEvent) {
    event.preventDefault();
    send.mutate(() => settingsApi.addReference(kind, values));
  }
  const put = (name: string, text: string) => setValues({ ...values, [name]: text });
  return (
    <Dialog title={row ? `Change ${row.record.name}` : `New ${ONE[kind]}`} side onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        {FIELDS[kind].map((f) => {
          const choices = f.name === "account" ? ["", ...data.accounts.filter((a) => a.status !== "not approved").map((a) => a.key)] : f.name === "bank" ? ["", ...banks] : f.name === "calendar" ? ["", ...data.calendars.map((c) => c.code)] : f.choices;
          return (
            <label key={f.name}>{f.label}{f.optional && " (can be empty)"}
              {choices ? (
                <select value={values[f.name]} required={!f.optional} onChange={(e) => put(f.name, e.target.value)}>
                  {choices.includes(values[f.name]) ? null : <option value={values[f.name]}>{values[f.name]}</option>}
                  {choices.map((c) => <option key={c} value={c}>{c || (f.name === "calendar" ? "CLEM's own day" : "Choose one")}</option>)}
                </select>
              ) : (
                <input type={f.date ? "date" : "text"} value={values[f.name]} required={!f.optional} maxLength={80}
                  readOnly={!!row && (f.name === "code" || (kind === "banks" || kind === "payouts") && f.name === "name")} onChange={(e) => put(f.name, e.target.value)} />
              )}
              {f.help && <span className="small soft">{f.help}</span>}
              {wrong.filter((p) => p.column === f.name).map((p) => <span key={p.fix} className="problem">{p.fix}</span>)}
            </label>
          );
        })}
        <Problem error={send.error} />
        <div><Button type="submit" kind="main" disabled={send.isPending}>{send.isPending ? "Checking…" : "Ask a senior to approve"}</Button></div>
      </form>
    </Dialog>
  );
}
