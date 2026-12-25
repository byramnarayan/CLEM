/**
 * File:    src/features/auth/components/LoginPage.tsx
 * Feature: auth
 * Moved:   from src/features/login/LoginPage.tsx. Only the imports changed.
 */
import { type FormEvent, useState } from "react";
import { usePeople } from "@/api/auth/hooks";
import { ApiError } from "@/api/core/errors";
import { useAuth } from "@/auth/AuthContext";
import { Button } from "@/components/ui/Button";
import { Logo } from "@/components/ui/Logo";
import { PixelField } from "@/components/ui/PixelField";
import { Problem } from "@/components/ui/Status";
import "./login.css";

const WHAT_THEY_DO: Record<string, string> = {
  analyst: "Checks duplicates and unusual cash", treasurer: "Proposes what to do", checker: "Approves or rejects",
  admin: "Adds and blocks people", senior: "Takes over when time runs out", data_owner: "Looks after bank feeds", model_owner: "Approves what CLEM learns",
};

export function LoginPage() {
  const { signIn } = useAuth();
  const people = usePeople();
  // Without a list this is a live system. In the demo, a person who was added signs in with an email too.
  const demo = people.data ?? [], live = people.error instanceof ApiError && people.error.status === 404;
  const [chosen, setChosen] = useState<string | null>("treasurer");
  const [email, setEmail] = useState("");
  const byEmail = people.isError || chosen === null;
  const username = byEmail ? email : chosen;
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
      <section className="login-story deep">
        <PixelField />
        <div className="login-words corners">
          <h1>See which payments may be short of cash.</h1>
          <p>What to do, and how long you can wait.</p>
        </div>
      </section>
      <form className="login-box stack" onSubmit={send}>
        <Logo />
        <fieldset hidden={people.isError}>
          <legend>Who are you?</legend>
          {demo.map((p) => (
            <label key={p.username} className={`person${p.username === username ? " person-on" : ""}`}>
              <input type="radio" name="who" checked={p.username === chosen} onChange={() => setChosen(p.username)} />
              <span><strong>{p.name}</strong>, {p.role_name}<br /><span className="small soft">{WHAT_THEY_DO[p.role]}</span></span>
            </label>
          ))}
          <label className={`person${chosen === null ? " person-on" : ""}`}>
            <input type="radio" name="who" checked={chosen === null} onChange={() => setChosen(null)} />
            <span><strong>Someone else</strong><br /><span className="small soft">Sign in with your own email</span></span>
          </label>
        </fieldset>
        {people.isError && <h2>Sign in</h2>}
        <Problem error={live ? null : people.error} />
        {byEmail && <label>Email<input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required autoComplete="username" /></label>}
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
