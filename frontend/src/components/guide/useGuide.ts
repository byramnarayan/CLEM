import { useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router";
import { get, post } from "@/api/client";
import { useAuth } from "@/auth/AuthContext";
import { STEPS, type StepResult } from "./steps";

/** Remembers which steps are done, and runs the next one. */
export function useGuide() {
  const queries = useQueryClient();
  const open = useNavigate();
  const { switchTo } = useAuth();
  const [done, setDone] = useState<StepResult[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  async function run(position: number) {
    setBusy(true);
    setError(null);
    try {
      const result = await STEPS[position].run({ get, post, switchTo, open });
      setDone((before) => [...before.slice(0, position), result]);
    } catch (problem) {
      setError(problem as Error);
    } finally {
      await queries.invalidateQueries();
      setBusy(false);
    }
  }

  return {
    done, busy, error, next: STEPS[done.length] ?? null,
    runNext: () => run(done.length),
    startAgain: () => { setDone([]); return run(0); },
  };
}
