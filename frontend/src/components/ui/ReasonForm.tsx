import { type FormEvent, useState } from "react";
import { Button } from "./Button";
import { Problem } from "./Status";

interface Props {
  choices?: Record<string, string>;
  label: string;
  required?: boolean;
  action: string;
  danger?: boolean;
  busy: boolean;
  error: Error | null;
  onSend: (text: string, code: string) => void;
}

/** Asks why, with an optional list of common reasons. Used for every correction and rejection. */
export function ReasonForm({ choices, label, required = true, action, danger, busy, error, onSend }: Props) {
  const [text, setText] = useState("");
  const [code, setCode] = useState("");
  function send(event: FormEvent) {
    event.preventDefault();
    onSend(text, code);
  }
  return (
    <form className="stack" onSubmit={send}>
      {choices && (
        <label>
          Reason
          <select value={code} onChange={(e) => setCode(e.target.value)} required>
            <option value="">Choose a reason</option>
            {Object.entries(choices).map(([key, words]) => <option key={key} value={key}>{words}</option>)}
          </select>
        </label>
      )}
      <label>
        {label}
        <textarea rows={3} value={text} onChange={(e) => setText(e.target.value)} required={required} minLength={required ? 3 : 0} />
      </label>
      <Problem error={error} />
      <div><Button type="submit" kind={danger ? "danger" : "main"} disabled={busy}>{busy ? "Saving…" : action}</Button></div>
    </form>
  );
}
