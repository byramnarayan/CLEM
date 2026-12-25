/**
 * File:    src/features/proof/components/ProofPage.tsx
 * Feature: proof
 * Moved:   from src/features/proof/ProofPage.tsx. Only the imports changed.
 */
"use client";

import { useProof } from "@/api/proof/hooks";
import { Badge } from "@/components/ui/Badge";
import { Loaded } from "@/components/ui/Status";
import { AgentProof } from "./agent/AgentProof";
import { CovariateProof } from "./CovariateProof";
import { ForecastProof } from "./ForecastProof";
import { LearningProof } from "./LearningProof";
import { RankingProof } from "./RankingProof";
import "./proof.css";

/** Saved test results. Opening this page never calls a model. */
export function ProofPage() {
  const query = useProof();
  return (
    <Loaded query={query}>
      {(data) => (
        <div className="stack">
          <div>
            <div className="row"><h1>Does each model earn its place?</h1><Badge tone="amber">Made-up data</Badge></div>
            <p className="soft">These are saved test results. Weak results are shown in the same way as good ones.</p>
          </div>
          <RankingProof test={data.ranking} />
          <ForecastProof test={data.forecast} running={data.running} />
          <CovariateProof />
          <AgentProof test={data.agent} running={data.running} />
          <LearningProof model={data.learning} />
        </div>
      )}
    </Loaded>
  );
}
