/**
 * File:    src/features/auth/components/WelcomePage.tsx
 * Feature: auth
 * Purpose: A new person chooses a password, with the link from the email and the code from the person who approved.
 */
"use client";

import { type FormEvent, useEffect, useState } from "react";
import { authApi } from "@/api/auth/requests";
import { Button } from "@/components/ui/Button";
import { Logo } from "@/components/ui/Logo";
import { Problem } from "@/components/ui/Status";
import { passwordProblem } from "../services/password";
import "./login.css";

export function WelcomePage() {
  const [link, setLink] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [again, setAgain] = useState("");
  const [error, setError] = useState<Error | null>(null);
  const [step, setStep] = useState<"form" | "busy" | "done">("form");

  useEffect(() => {
    // The part after "#" never goes to a server. It also leaves the address bar and the browser history.
    const given = window.location.hash.slice(1);
    setLink((before) => before ?? given);
    window.history.replaceState(null, "", window.location.pathname);
  }, []);

  async function send(event: FormEvent) {
    event.preventDefault();
    const problem = passwordProblem(password, again);
    if (problem) return setError(new Error(problem));
    setStep("busy");
    setError(null);
    try {
      await authApi.firstPassword(link ?? "", code, password);
      setStep("done");
    } catch (refused) {
      setError(refused as Error);
      setStep("form");
    }
  }

  if (link === null) return null;
  return (
    <main className="welcome stack">
      <Logo />
      {step === "done" ? (
        <>
          <h1>Your password is saved</h1>
          <p>Sign in with your email and your new password.</p>
          <div><a className="button button-main" href="/">Go to the sign-in</a></div>
        </>
      ) : !link ? (
        <>
          <h1>This link is not complete</h1>
          <p>Open the link in your email again, and copy all of it. If it does not work, ask your Admin for a new one.</p>
        </>
      ) : (
        <form className="stack" onSubmit={send}>
          <h1>Choose your password</h1>
          <p className="soft">You need the code with 6 digits. The person who approved you tells you the code.</p>
          <label>Code<input type="text" inputMode="numeric" autoComplete="one-time-code" pattern="[0-9]{6}" maxLength={6} value={code} onChange={(e) => setCode(e.target.value.trim())} required autoFocus title="6 digits" /></label>
          <label>New password<input type="password" autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} required /></label>
          <p className="small soft">Use at least 12 characters. A few words together are easy to remember. Do not use your name.</p>
          <label>The same password again<input type="password" autoComplete="new-password" value={again} onChange={(e) => setAgain(e.target.value)} required /></label>
          <Problem error={error} />
          <Button type="submit" kind="main" disabled={step === "busy"}>{step === "busy" ? "Saving…" : "Save the password"}</Button>
        </form>
      )}
    </main>
  );
}
