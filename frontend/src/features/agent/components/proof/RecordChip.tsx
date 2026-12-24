/**
 * File:    src/features/agent/components/proof/RecordChip.tsx
 * Feature: agent
 * Moved:   from src/features/case/agent/proof/RecordChip.tsx. Only the imports changed.
 */
import { useState } from "react";
import type { Investigation } from "@/api/cases/types";
import { Dialog } from "@/components/ui/Dialog";
import { recordKind, shownFields } from "../../services/words";

/** One record behind a statement. Click it to read what the record said at that time. */
export function RecordChip({ id, records }: { id: string; records: Investigation["records"] }) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button type="button" className="record" onClick={() => setOpen(true)} title={`Open: ${recordKind(id)}`}>{id}</button>
      {open && (
        <Dialog title={`${recordKind(id)} (${id})`} onClose={() => setOpen(false)}>
          <RecordFields id={id} records={records} />
        </Dialog>
      )}
    </>
  );
}

function RecordFields({ id, records }: { id: string; records: Investigation["records"] }) {
  if (!records) return <p className="soft">The detail was not kept for this older explanation. Click "Look again" to make a new one.</p>;
  const record = records[id];
  if (!record) return <p className="soft">The agent did not read this record. That is why the claim was rejected.</p>;
  return (
    <div className="stack">
      <p className="small soft">This is what the record said when the explanation was made. It does not change later.</p>
      <table className="record-fields">
        <tbody>
          {shownFields(record).map(([name, value]) => <tr key={name}><th scope="row">{name}</th><td>{value}</td></tr>)}
        </tbody>
      </table>
    </div>
  );
}
