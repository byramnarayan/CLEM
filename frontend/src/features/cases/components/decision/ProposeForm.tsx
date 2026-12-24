/**
 * File:    src/features/cases/components/decision/ProposeForm.tsx
 * Feature: cases
 * Moved:   from src/features/case/decision/ProposeForm.tsx. Only the imports changed.
 */
import { type FormEvent, useState } from "react";
import { casesApi } from "@/api/cases/requests";
import type { Card } from "@/api/cases/types";
import { useSend } from "@/api/core/useSend";
import { Button } from "@/components/ui/Button";
import { Problem } from "@/components/ui/Status";

export function ProposeForm({ id, card }: { id: number; card: Card }) {
  const choices = card.options.filter((o) => o.available);
  const [option, setOption] = useState(card.option ?? choices[0]?.id ?? "");
  const [reason, setReason] = useState("");
  const send = useSend();
  const differs = option !== card.option;
  function submit(event: FormEvent) {
    event.preventDefault();
    send.mutate(() => casesApi.propose(id, { card_version: card.version, option, reason }));
  }
  return (
    <form className="stack" onSubmit={submit}>
      <div className="row">
        {choices.map((o) => (
          <label key={o.id} className="choice">
            <input type="radio" name="option" checked={option === o.id} onChange={() => setOption(o.id)} /> {o.label}
          </label>
        ))}
      </div>
      {card.advice === "wait" && (
        <p className="small soft">CLEM advises you to wait for now. You can still ask for approval early.</p>
      )}
      <label>
        {differs ? "Why do you choose something else? (needed)" : "Note (optional)"}
        <input type="text" value={reason} onChange={(e) => setReason(e.target.value)} required={differs} minLength={differs ? 3 : 0} />
      </label>
      <Problem error={send.error} />
      <div><Button type="submit" kind="main" disabled={send.isPending}>{send.isPending ? "Saving…" : "Send for approval"}</Button></div>
    </form>
  );
}
