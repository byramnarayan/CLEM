/**
 * File:    src/features/estimates/learning/components/LearningPage.tsx
 * Feature: estimates
 * Moved:   from src/features/learning/LearningPage.tsx. Only the imports changed.
 */
"use client";

import { useLearning } from "@/api/learning/hooks";
import { Loaded } from "@/components/ui/Status";
import { FeedbackList } from "./FeedbackList";
import { LimitSuggestions } from "./LimitSuggestions";
import { ModelPanel } from "./ModelPanel";

export function LearningPage() {
  const query = useLearning();
  return (
    <Loaded query={query}>
      {(data) => (
        <div className="stack">
          <div>
            <h1>What CLEM learns from people</h1>
            <p className="soft">Learning can raise a case to critical. It can never lower the fixed rule, or change approvals and limits by itself.</p>
          </div>
          <ModelPanel data={data} />
          <LimitSuggestions data={data} />
          <FeedbackList data={data} />
        </div>
      )}
    </Loaded>
  );
}
