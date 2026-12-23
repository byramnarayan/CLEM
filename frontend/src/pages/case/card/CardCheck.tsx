import { useQuery } from "@tanstack/react-query";
import { get } from "@/api/client";
import { Loaded, Notice } from "@/components/ui/Status";

interface Check { same: boolean; saved: string; rebuilt: string; facts: object }

/** Rebuilds the card from its saved facts, so anyone can prove how the advice was made. */
export function CardCheck({ id, version }: { id: number; version: number }) {
  const query = useQuery({ queryKey: ["check", id, version], queryFn: () => get<Check>(`/cases/${id}/cards/${version}/check`) });
  return (
    <Loaded query={query}>
      {(check) => (
        <div className="stack">
          <Notice tone={check.same ? "green" : "red"}>
            {check.same ? `CLEM rebuilt card ${version} from its saved facts and got the same answer: "${check.saved}".`
              : `The rebuilt card is different. Saved: "${check.saved}". Rebuilt: "${check.rebuilt}".`}
          </Notice>
          <details>
            <summary>See every saved fact</summary>
            <pre className="facts">{JSON.stringify(check.facts, null, 2)}</pre>
          </details>
        </div>
      )}
    </Loaded>
  );
}
