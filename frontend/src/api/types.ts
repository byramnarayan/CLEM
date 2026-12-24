/** The shapes the server sends. They match backend/app/api/views. */
export interface Person { id: number; name: string; role: string; username: string; role_name?: string }
export interface Me extends Person { role_name: string; may: string[]; timezone: string }

/** One "How is this calculated?" note. */
export interface Note { title: string; formula: string; figures: { name: string; value: string }[]; limit: string }

/** One step of a combined funding plan. The state is there only after somebody proposed it. */
export interface PlanPart {
  kind: "borrow" | "own_cash" | "delay"; label: string; amount: number; cost: number;
  state?: "planned" | "waiting" | "done" | "failed";
}

export type Advice = "wait" | "act" | "accept_risk" | "hold" | "no_action" | "no_advice";

export interface CaseRow {
  id: number; type: string; type_name: string; title: string; step: string; critical: boolean;
  critical_by: "rule" | "model" | "person"; priority: number; owner: Person; account: string | null;
  currency: string; clock_ends_at: string | null; clock_label: string | null; escalated: boolean;
  opened_at: string; closed_at: string | null; advice: Advice | null; headline: string | null;
  shortfall: number | null;
}

export interface Option {
  id: string; label: string; cost_if_needed: number; cost_if_not_needed: number; available: boolean;
  why_not: string | null; parts?: PlanPart[];
}

export interface ArrivalFact {
  flow_id: number; party: string; waited: number; left: number; chance: number; low: number; high: number; cases: number;
  arrived: number; based_on: string;
}

export interface Card {
  version: number; made_at: string; kind: "funding" | "amount"; advice: Advice; headline: string;
  option: string | null; amount: number; shortfall: number; causes: string[]; options: Option[];
  break_even: number | null; cost_of_failing: number | null; decide_by: string | null;
  confidence: "solid" | "close call" | null; chance: number | null; chance_low: number | null;
  chance_high: number | null; notes: string[]; balance: number | null;
  payment: { reference: string; party: string; amount: number; due_at: string; hard_deadline: boolean } | null;
  receipts: { id: number; label: string; amount: number; late: boolean; chance: number }[];
  arrival_facts: ArrivalFact[]; feed_ok: boolean; many_late: boolean; scheduled?: number | null; actual?: number;
  missing?: number; explain: Note[];
}

export interface Proposal {
  id: number; card_version: number; option: string; label: string; parts: PlanPart[] | null; amount: number;
  reason: string; status: string;
  proposed_by: Person; proposed_at: string; decided_by: Person | null; decided_at: string | null;
  decision_reason: string | null;
}

export interface Claim { text: string; records: string[]; problem?: string }
export interface Investigation {
  id: number; made_at: string; mode: "agent" | "template"; model: string | null; cause: string; claims: Claim[];
  rejected_claims: Claim[]; draft: string; seconds: number; note: string; checks: string[];
  tool_calls: { tool: string; records: string[]; chosen_by?: "clem" | "model" }[];
  /** What each record said then. Null for explanations made before CLEM kept this. */
  records: Record<string, Record<string, unknown>> | null;
}

export interface CaseDetail extends CaseRow {
  now: string; card: Card | null;
  versions: { version: number; made_at: string; headline: string; advice: Advice; chance: number | null; shortfall: number }[];
  expected: {
    id: number; reference: string; party: string; clearing_agent: string; amount: number; settled: number;
    due_at: string; tolerance: number; status: string;
  } | null;
  past_delays: number[]; proposals: Proposal[];
  timeline: { id: number; move: string; by: string; at: string; text: string; evidence: string[] }[];
  investigation: Investigation | null; investigating: boolean;
  messages: { id: number; text: string; received_at: string; read_by: string | null; category: string }[];
  suggested_matches: { id: number; rule: string; amount: number; reference: string }[];
  outcome: { predicted: number | null; shortfall_happened: boolean | null; actual_cost: number; note: string } | null;
  similar: { case: string; old: string; new: string; reason: string; by: string; at: string } | null;
  why_marked: string;
  can: {
    propose: boolean; answer: number | null; review: boolean; dismiss: boolean; finish: boolean; accept: boolean;
    match: boolean;
  };
  reasons: { mark: Record<string, string>; dismiss: Record<string, string> };
}

export interface Flow {
  id: number; reference: string; party: string; direction: "in" | "out"; kind: string; amount: number;
  settled: number; due_at: string; settled_at: string | null; status: string; hard_deadline: boolean; late: boolean;
}
export interface Point { at: string; balance: number }
export interface AccountView {
  id: number; name: string; code: string; bank: string; currency: string; balance: number; feed_ok: boolean;
  past: Point[]; planned: Point[]; flows: Flow[];
  forecast: { model: string; made_at: string; slots: { start: string; low: number; middle: number; high: number }[] } | null;
}

export interface FeedView {
  id: number; code: string; name: string; state: "healthy" | "silent"; last_signal: string; limit_minutes: number;
  accounts: string[];
}

export interface ModelView {
  id: number; version: number; status: string; note: string; trained_at: string; trained_by: string;
  decided_by: string | null; weights: { label: string; weight: number }[];
  metrics: {
    trained_on: number; tested_on: number; passed: boolean; reason: string;
    old: { missed_critical: number; corrections: number }; new: { missed_critical: number; corrections: number };
  };
}
export interface LearningView {
  usable_reviews: number; reviews_needed: number; reviews_by_people: number; models: ModelView[];
  limits: { id: number; party: string; old: number; new: number; evidence: string; status: string; decided_by: string | null }[];
  feedback: { id: number; kind: string; case: string; old: string; new: string; reason: string; by: string; at: string; result: string | null }[];
}

export interface SettingView {
  key: string; label: string; unit: string; help: string; low: number; high: number; value: number | null;
  version: number; set_by: string | null; approved_by: string | null;
}
export interface SettingsView {
  settings: SettingView[];
  changes: {
    id: number; key: string; label: string; old: number | null; new: number; reason: string; status: string;
    asked_by: Person; asked_at: string; answered_by: Person | null;
  }[];
}

export interface DemoView {
  now: string; running: boolean; speed: number; broken_feeds: string[]; shortcuts: string[];
  buttons: { name: string; label: string; help: string }[];
}

export interface Figure { amount: number; cases: number[] }
export type ValueResult = "avoided" | "not_needed" | "missed" | "no_cost" | "not_known";
export interface ValueCase {
  id: number; title: string; currency: string; result: ValueResult; shortfall: number; cost_if_missed: number;
  cost_of_fix: number; funded: boolean; cost_avoided: number; minutes_to_decide: number | null; counted_with: number | null;
}
export interface ValueTotals {
  currency: string; at_risk_now: Figure; protected: Figure; fix_cost: Figure; cost_avoided: Figure; cost_of_misses: Figure;
  minutes_to_decide: { average: number | null; cases: number[] }; not_known: number[];
}
export interface ValueView {
  now: string; totals: ValueTotals[]; cases: ValueCase[]; explain: Note[];
  holds: { id: number; title: string; currency: string; actual: number | null; scheduled: number | null; decision: string | null }[];
}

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
export interface ProofView {
  running: string | null;
  forecast: SavedTest<{ examples: number; models: ForecastModel[] }> | null;
  agent: SavedTest<{ cases: AgentCaseResult[]; summary: AgentSummary }> | null;
  learning: { version: number; status: string; metrics: ModelView["metrics"]; trained_at: string } | null;
}

export interface UploadProblem { row: number; column: string; value: string; fix: string }
export interface UploadAnswer {
  rows: number; problem_count: number; problems: UploadProblem[]; new: number; already_known: number; saved: boolean;
}
