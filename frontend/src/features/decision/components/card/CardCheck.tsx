/**
 * File:    src/features/decision/components/card/CardCheck.tsx
 * Feature: decision
 * Moved:   from src/features/case/card/CardCheck.tsx. Only the imports changed.
 */
import { useCardCheck } from "@/api/cases/hooks";
import { Loaded, Notice } from "@/components/ui/Status";

/** Rebuilds the card from its saved facts, so anyone can prove how the advice was made. */
export function CardCheck({ id, version }: { id: number; version: number }) {
  const query = useCardCheck(id, version);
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
