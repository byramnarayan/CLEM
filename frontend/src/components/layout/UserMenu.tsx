import { useState } from "react";
import { usePeople } from "@/api/auth/hooks";
import { useAuth, useMe } from "@/auth/AuthContext";
import { Problem } from "@/components/ui/Status";

export function UserMenu() {
  const me = useMe();
  const { switchTo, signOut } = useAuth();
  const [error, setError] = useState<Error | null>(null);
  const people = usePeople(!me.live).data;
  // Switching is only for the demo people, who share one password.
  const demo = people?.some((p) => p.username === me.username) ? people : null;
  function change(value: string) {
    setError(null);
    const task = value === "out" || !switchTo ? signOut() : switchTo(value);
    task.catch(setError);
  }
  return (
    <div className="user">
      <label className="user-label">
        <span className="hidden">Signed in as</span>
        <select value={me.username} onChange={(e) => change(e.target.value)}>
          {(demo ?? [me]).map((p) => (
            <option key={p.username} value={p.username} disabled={!switchTo && p.username !== me.username}>
              {p.name}, {p.role_name}
            </option>
          ))}
          <option value="out">Sign out</option>
        </select>
      </label>
      <Problem error={error} />
    </div>
  );
}
