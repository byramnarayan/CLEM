/**
 * File:    src/features/settings/components/people/PersonForm.tsx
 * Feature: settings
 * Purpose: The form for a new person, another role, a new link, a block, and the end of a block.
 */
import { type FormEvent, useState } from "react";
import { authApi } from "@/api/auth/requests";
import type { PeopleView, PersonRow } from "@/api/auth/types";
import { useSend } from "@/api/core/useSend";
import { Button } from "@/components/ui/Button";
import { Dialog } from "@/components/ui/Dialog";
import { Problem } from "@/components/ui/Status";

export type Act = "add" | "role" | "link" | "block" | "unblock";
const TITLES: Record<Act, string> = { add: "Add a person", role: "Change the role", link: "New link for a password", block: "Block", unblock: "End the block" };
const HELP: Record<Act, string> = {
  add: "Another person must approve this. Then the new person gets an email.",
  role: "Another person must approve this. Then this person must sign in again.",
  link: "For a person who forgot the password, or whose link has ended. Another person must approve this. The old password works until a new one is chosen.",
  block: "This works at once. This person is signed out, and their open cases go to other people.",
  unblock: "Another person must approve this.",
};

export function PersonForm({ act, person, roles, onClose }: { act: Act; person?: PersonRow; roles: PeopleView["roles"]; onClose: () => void }) {
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [role, setRole] = useState(person?.role ?? "");
  const [reason, setReason] = useState("");
  const send = useSend(onClose);
  function submit(event: FormEvent) {
    event.preventDefault();
    send.mutate(() => act === "add" ? authApi.addPerson({ name, email, role, reason })
      : act === "role" ? authApi.changeRole(person!.id, role, reason) : authApi.personAct(person!.id, act, reason));
  }
  return (
    <Dialog title={person ? `${TITLES[act]}: ${person.name}` : TITLES[act]} onClose={onClose}>
      <form className="stack" onSubmit={submit}>
        <p className="soft">{HELP[act]}</p>
        {act === "add" && (
          <>
            <label>Name<input type="text" value={name} onChange={(e) => setName(e.target.value)} required minLength={2} maxLength={80} /></label>
            <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required maxLength={200} /></label>
          </>
        )}
        {(act === "add" || act === "role") && (
          <label>Role
            <select value={role} onChange={(e) => setRole(e.target.value)} required>
              <option value="">Choose a role</option>
              {roles.map((r) => <option key={r.id} value={r.id}>{r.name}</option>)}
            </select>
          </label>
        )}
        <label>Why?<input type="text" value={reason} onChange={(e) => setReason(e.target.value)} required minLength={3} maxLength={400} /></label>
        <Problem error={send.error} />
        <div><Button type="submit" kind={act === "block" ? "danger" : "main"} disabled={send.isPending}>{send.isPending ? "Saving…" : act === "block" ? "Block now" : "Ask for approval"}</Button></div>
      </form>
    </Dialog>
  );
}
