/**
 * File:    src/features/decision/components/planner/CompareTable.tsx
 * Feature: decision
 * Purpose: The card of each case beside the plan for the account, so people can check the plan before it decides.
 */
import { useComparison } from "@/api/plans/hooks";
import { Panel } from "@/components/ui/Panel";
import { Loaded } from "@/components/ui/Status";

export function CompareTable({ account, on }: { account: number; on: boolean }) {
  const query = useComparison();
  return (
    <Panel title={on ? "The plan beside the old cards" : "The cards today, beside this plan"}>
      <Loaded query={query}>
        {({ accounts }) => {
          const found = accounts.find((a) => a.account_id === account)?.differences ?? [];
          return found.length === 0 ? <p className="soft">There is no difference now.</p> : (
            <div className="scroll-x">
              <table>
                <thead><tr><th>Payment</th><th>What</th><th>Card for each case</th><th>Plan for the account</th></tr></thead>
                <tbody>{found.map((d) => <tr key={`${d.payment} ${d.what}`}><td>{d.payment}</td><td>{d.what}</td><td>{d.card}</td><td>{d.plan}</td></tr>)}</tbody>
              </table>
            </div>
          );
        }}
      </Loaded>
    </Panel>
  );
}
