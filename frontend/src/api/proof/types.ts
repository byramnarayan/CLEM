/** Shapes that match backend/app/proof. */
import type { ModelView } from "@/api/learning/types";

export interface ForecastModel { name: string; score: number; inside_range: number; by_time: { known_until: string; score: number }[] }

export interface AgentCaseResult {
  key: string; group: string; story: string; right_answer: string; answer: string; used_ai: boolean; model: string | null;
  right: boolean; model_right: boolean; refused_cause: string | null; broken_rules: string[];
  claims_shown: number; claims_rejected: number; made_up_numbers: number; reads: number; seconds: number; note: string;
}

export interface AgentSummary {
  total: number; tested: number; right: number; model_right: number; causes_refused: number; traps: number; traps_passed: number;
  claims_shown: number; claims_rejected: number; made_up_numbers: number; template_used: number; average_seconds: number | null;
}

export interface SavedTest<T> {
  status: "running" | "finished" | "stopped" | "failed"; at: string; run_by: string; note: string; shipped: boolean; result: T;
}

export type Method = "clem" | "largest" | "oldest";
export interface RankingTest {
  total: number; right: Record<Method, number>;
  cases: { story: string; right_answer: string; chosen: Record<Method, string>; right: Record<Method, boolean>; losses: Record<string, number> }[];
}

export interface ProofView {
  running: string | null;
  ranking: RankingTest;
  forecast: SavedTest<{ examples: number; models: ForecastModel[] }> | null;
  agent: SavedTest<{ cases: AgentCaseResult[]; summary: AgentSummary }> | null;
  learning: { version: number; status: string; metrics: ModelView["metrics"]; trained_at: string } | null;
}

interface CovariateFigures { loss: number | null; special_loss: number | null; inside: number | null }

export interface CovariateAccount {
  id: number; name: string; real_days: number; on: boolean; asked_by: string | null; may_ask: boolean; may_answer: boolean;
  /** It is on, and the newest test does not pass any more. */
  warning: boolean;
  test: {
    status: "running" | "finished" | "failed"; at: string; by: string; passed: boolean; note?: string; lacks?: string[];
    models?: Record<"simple" | "plain" | "extra", CovariateFigures>;
  } | null;
}

/** Does the forecast get better when it knows more about the day? */
export interface CovariateView {
  chronos: string | null; problem: string | null; knows: string[]; needs: { days: number; special: number }; pay_days: number[];
  may_test: boolean; may_set_days: boolean; running: string | null; accounts: CovariateAccount[];
}
