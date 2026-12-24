/**
 * File:    src/features/stress/components/smallest/SmallestList.tsx
 * Feature: stress
 * Moved:   from src/features/stress/smallest/SmallestList.tsx. Only the imports changed.
 */
import type { SmallestProblem } from "@/api/stress/types";
import { Badge } from "@/components/ui/Badge";
import { Panel } from "@/components/ui/Panel";
import { breaks, pairWords } from "../../services/words";

/** Works backwards: how little must go wrong before a payment fails? The tightest payment comes first. */
export function SmallestList({ rows, share }: { rows: SmallestProblem[]; share: number }) {
  return (
    <Panel title="The smallest problem that breaks each payment">
      <p className="small soft">The payment with the least room comes first.</p>
      <ul className="stress-list">
        {rows.map((row) => {
          const pair = pairWords(row);
          return (
            <li key={row.id}>
              <div className="row">
                <strong>{row.reference}</strong><span className="small soft">{row.party}, from {row.account}</span>
                {row.unsure ? <Badge tone="amber">Cannot confirm</Badge> : row.already ? <Badge tone="red">Already failing now</Badge>
                  : !row.realistic && <Badge tone="green">No realistic problem found</Badge>}
              </div>
              <p>{breaks(row)}</p>
              {!row.realistic && !row.already && <p className="small soft">That is more than {share}% of the cash in the account now, so CLEM does not call it realistic.</p>}
              {pair && <p className="small soft">{pair}</p>}
            </li>
          );
        })}
      </ul>
    </Panel>
  );
}
