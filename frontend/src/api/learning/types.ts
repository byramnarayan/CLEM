/** Shapes that match backend/app/api/routes/learning.py. */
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
