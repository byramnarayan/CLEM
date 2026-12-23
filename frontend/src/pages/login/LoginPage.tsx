import { useQuery } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";
import { get } from "@/api/client";
import type { Person } from "@/api/types";
import { useAuth } from "@/auth/AuthContext";
import { Button } from "@/components/ui/Button";
import { Problem } from "@/components/ui/Status";
import "./login.css";

const WHAT_THEY_DO: Record<string, string> = {
  analyst: "Checks duplicates and unusual cash", treasurer: "Proposes what to do", checker: "Approves or rejects",
  senior: "Takes over when time runs out", data_owner: "Looks after bank feeds", model_owner: "Approves what CLEM learns",
};

export function LoginPage() {
  const { signIn } = useAuth();
  const people = useQuery({ queryKey: ["people"], queryFn: () => get<Person[]>("/auth/people") });
  const [username, setUsername] = useState("treasurer");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<Error | null>(null);
  const [busy, setBusy] = useState(false);

  async function send(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await signIn(username, password);
    } catch (problem) {
      setError(problem as Error);
      setBusy(false);
    }
  }

  return (
    <div className="login">
      <form className="login-box stack" onSubmit={send}>
        <div>
          <h1>CLEM</h1>
          <p className="soft">Shows which payments may be short of cash, what to do, and how long you can wait.</p>
        </div>
        <fieldset>
          <legend>Who are you?</legend>
          {(people.data ?? []).map((p) => (
            <label key={p.username} className={`person${p.username === username ? " person-on" : ""}`}>
              <input type="radio" name="who" checked={p.username === username} onChange={() => setUsername(p.username)} />
              <span><strong>{p.name}</strong>, {p.role_name}<br /><span className="small soft">{WHAT_THEY_DO[p.role]}</span></span>
            </label>
          ))}
        </fieldset>
        <Problem error={people.error} />
        <label>
          Password
          <input type="password" value={password} onChange={(e) => setPassword(e.target.value)} required autoFocus autoComplete="current-password" />
        </label>
        <Problem error={error} />
        <Button type="submit" kind="main" disabled={busy}>{busy ? "Signing in…" : "Sign in"}</Button>
      </form>
    </div>
  );
}
