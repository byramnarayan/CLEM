/**
 * File:    src/features/settings/components/people/PeoplePart.tsx
 * Feature: settings
 * Purpose: Who may use CLEM. The Admin asks, and another person approves. Only a block works at once.
 */
import { useState } from "react";
import { usePeopleList } from "@/api/auth/hooks";
import { authApi } from "@/api/auth/requests";
import type { PeopleView, PersonRow } from "@/api/auth/types";
import { useSend } from "@/api/core/useSend";
import { useMe } from "@/auth/AuthContext";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Loaded, Notice, Problem } from "@/components/ui/Status";
import { dateTime } from "@/lib/format";
import { PERSON_STATUS } from "../../services/people";
import { PeopleChanges } from "./PeopleChanges";
import { type Act, PersonForm } from "./PersonForm";

export function PeoplePart() {
  const query = usePeopleList();
  const [form, setForm] = useState<{ act: Act; person?: PersonRow } | null>(null);
  return (
    <Loaded query={query}>
      {(data) => (
        <div className="stack">
          <p className="soft">The Admin asks for a new person or another role, and a different person approves it. The new person gets a link by email, and the code from the person who approved. An Admin cannot decide about money.</p>
          <PeopleChanges data={data} />
          {data.may_manage && <div><Button kind="main" onClick={() => setForm({ act: "add" })}>Add a person</Button></div>}
          <List data={data} onAct={(act, person) => setForm({ act, person })} />
          {form && <PersonForm act={form.act} person={form.person} roles={data.roles} onClose={() => setForm(null)} />}
        </div>
      )}
    </Loaded>
  );
}

function List({ data, onAct }: { data: PeopleView; onAct: (act: Act, person: PersonRow) => void }) {
  const me = useMe();
  const [link, setLink] = useState<{ name: string; sent: boolean; link: string | null } | null>(null);
  const send = useSend();
  const again = (p: PersonRow) => send.mutate(async () => {
    setLink({ name: p.name, ...(await authApi.sendAgain(p.id)) });
    return { ok: true };
  });
  return (
    <section className="stack">
      {link && (link.sent ? <Notice tone="green">A new email is on its way to {link.name}. The code stays the same.</Notice> : (
        <Notice tone="amber">No email could be sent. Give this link to {link.name} yourself. It works only with the code.<div className="break-all"><code>{link.link}</code></div></Notice>
      ))}
      <Problem error={send.error} />
      <div className="scroll-x">
        <table>
          <thead><tr><th>Person</th><th>Role</th><th>State</th><th>Last sign-in</th>{data.may_manage && <th><span className="hidden">Change</span></th>}</tr></thead>
          <tbody>
            {data.people.map((p) => {
              const [words, tone] = PERSON_STATUS[p.status];
              return (
                <tr key={p.id}>
                  <td><strong>{p.name}</strong><div className="small soft">{p.email ?? "Demo person"}</div></td>
                  <td>{p.role_name}</td>
                  <td><Badge tone={tone}>{words}</Badge></td>
                  <td className="small">{p.last_sign_in ? dateTime(p.last_sign_in) : "Never"}</td>
                  {data.may_manage && (
                    <td>
                      {!p.demo && (
                        <div className="row">
                          {(p.status === "active" || p.status === "invited") && <Button onClick={() => onAct("role", p)}>Change role</Button>}
                          {p.link_open && <Button disabled={send.isPending} onClick={() => again(p)}>Send the link again</Button>}
                          {!p.link_open && (p.status === "active" || p.status === "invited") && <Button onClick={() => onAct("link", p)}>New link</Button>}
                          {(p.status === "active" || p.status === "invited") && p.id !== me.id && <Button onClick={() => onAct("block", p)}>Block</Button>}
                          {p.status === "blocked" && <Button onClick={() => onAct("unblock", p)}>End the block</Button>}
                        </div>
                      )}
                    </td>
                  )}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </section>
  );
}
