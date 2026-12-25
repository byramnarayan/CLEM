import { useQueryClient } from "@tanstack/react-query";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { useAuth } from "@/auth/AuthContext";
import { guideApi } from "./actions";
import type { Step, StepResult } from "./steps";

/** Remembers which steps are done, and runs the next one. */
export function useGuide(steps: Step[]) {
  const queries = useQueryClient();
  const router = useRouter();
  const { switchTo } = useAuth();
  const [done, setDone] = useState<StepResult[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  async function run(position: number) {
    setBusy(true);
    setError(null);
    try {
      const result = await steps[position].run({ api: guideApi, switchTo, open: (page) => router.push(page) });
      setDone((before) => [...before.slice(0, position), result]);
    } catch (problem) {
      setError(problem as Error);
    } finally {
      await queries.invalidateQueries();
      setBusy(false);
    }
  }

  return {
    done, busy, error, next: steps[done.length] ?? null,
    runNext: () => run(done.length),
    clear: () => { setDone([]); setError(null); },
    startAgain: () => { setDone([]); return run(0); },
  };
}
