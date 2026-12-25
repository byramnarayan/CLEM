/**
 * File:    src/features/estimates/components/ChangePayment.tsx
 * Feature: estimates
 * Purpose: Change or cancel one payment of the plan, for its own day only. A senior must approve it.
 */
import { type FormEvent, useState } from "react";
import { useSend } from "@/api/core/useSend";
import type { Flow } from "@/api/position/types";
import { settingsApi } from "@/api/settings/requests";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Problem } from "@/components/ui/Status";
import { ApiError } from "@/api/core/errors";
import { exactMoney } from "@/lib/format";

export function ChangePayment({ flow, currency, onClose }: { flow: Flow; currency: string; onClose: () => void }) {
  const [action, setAction] = useState("change");
  const [amount, setAmount] = useState("");
  const [why, setWhy] = useState("");
  const send = useSend(onClose);
  function submit(event: FormEvent) {
    event.preventDefault();
    send.mutate(() => settingsApi.addReference("payments", { reference: flow.reference, action, amount: action === "change" ? amount : "", why }));
  }
  const wrong = send.error instanceof ApiError ? send.error.problems : [];
  return (
    <Dialog title={`Change ${flow.reference}`} onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <p className="soft">{flow.direction === "in" ? "From" : "To"} {flow.party}, {exactMoney(flow.amount, currency)}. Only this one payment changes. It stays as it is until a senior approves.</p>
        <label>What do you want?
          <select value={action} onChange={(e) => setAction(e.target.value)}><option value="change">Change the amount</option><option value="cancel">Cancel it</option></select>
        </label>
        {action === "change" && <label>New amount<input type="text" required value={amount} onChange={(e) => setAmount(e.target.value)} /><span className="small soft">Written like 1,234.56</span></label>}
        <label>Reason<input type="text" required maxLength={200} value={why} onChange={(e) => setWhy(e.target.value)} /></label>
        {wrong.map((p) => <p key={p.column + p.fix} className="problem">{p.fix}</p>)}
        <Problem error={send.error} />
        <div><Button type="submit" kind="main" disabled={send.isPending}>Ask a senior to approve</Button></div>
      </form>
    </Dialog>
  );
}
