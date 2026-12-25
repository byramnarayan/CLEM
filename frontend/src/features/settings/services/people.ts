/** Words for people and for what was asked about them. */
import type { PeopleView, PersonChange, PersonRow } from "@/api/auth/types";
import type { Tone } from "@/components/ui/Badge";

export const PERSON_STATUS: Record<PersonRow["status"], [string, Tone]> = {
  active: ["Active", "green"], invited: ["Must choose a password", "amber"], waiting: ["Waits for approval", "amber"], blocked: ["Blocked", "red"],
};

export function changeWords(change: PersonChange, roles: PeopleView["roles"]): string {
  const role = (id?: string) => roles.find((r) => r.id === id)?.name ?? id ?? "";
  switch (change.kind) {
    case "add": return `is new: ${role(change.new?.role)}, ${change.new?.email}`;
    case "role": return `changes from ${role(change.old?.role)} to ${role(change.new?.role)}`;
    case "unblock": return "may sign in again";
    case "link": return "gets a new link for a password";
    default: return "was blocked";
  }
}
