/**
 * File:    src/features/agent/components/DraftMessage.tsx
 * Feature: agent
 * Moved:   from src/features/case/agent/DraftMessage.tsx. Only the imports changed.
 */
import { useState } from "react";
import { Button } from "@/components/ui/Button";

/** A message for a person to check, copy and send. CLEM never sends it. */
export function DraftMessage({ text }: { text: string }) {
  const [draft, setDraft] = useState(text);
  const [copied, setCopied] = useState(false);
  async function copy() {
    await navigator.clipboard.writeText(draft);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  }
  return (
    <details>
      <summary>Message to the bank (please check it before you send it)</summary>
      <div className="stack draft">
        <textarea rows={Math.min(draft.split("\n").length + 3, 16)} value={draft} onChange={(e) => setDraft(e.target.value)} aria-label="Message to the bank" />
        <div className="row"><Button onClick={copy}>{copied ? "Copied" : "Copy"}</Button><span className="small soft">CLEM does not send messages.</span></div>
      </div>
    </details>
  );
}
