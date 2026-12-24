/**
 * File:    src/features/agent/components/proof/ClaimList.tsx
 * Feature: agent
 * Moved:   from src/features/case/agent/proof/ClaimList.tsx. Only the imports changed.
 */
import type { Claim, Investigation } from "@/api/cases/types";
import { RecordChip } from "./RecordChip";

export function ClaimList({ claims, records }: { claims: Claim[]; records: Investigation["records"] }) {
  return (
    <ul className="claims">
      {claims.map((claim, i) => (
        <li key={i}>
          {claim.text}{" "}
          {claim.records.map((id) => <RecordChip key={id} id={id} records={records} />)}
          {claim.problem && <div className="small claim-problem">Rejected: {claim.problem}</div>}
        </li>
      ))}
    </ul>
  );
}
