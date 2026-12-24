/**
 * File:    src/features/proof/components/TestHead.tsx
 * Feature: proof
 * Moved:   from src/features/proof/TestHead.tsx. Only the imports changed.
 */
import { useSend } from "@/api/core/useSend";
import { proofApi } from "@/api/proof/requests";
import type { SavedTest } from "@/api/proof/types";
import { useMe } from "@/auth/AuthContext";
import { Button } from "@/components/ui/Button";
import { Problem } from "@/components/ui/Status";
import { dateTime } from "@/lib/format";

interface Props { kind: "forecast" | "agent"; test: SavedTest<unknown> | null; running: string | null; help: string }

/** When the test ran, who ran it, and the button to run it again. */
export function TestHead({ kind, test, running, help }: Props) {
  const may = useMe().may.includes("manage_learning");
  const send = useSend();
  const mine = running === kind;
  return (
    <div className="stack">
      <p className="small soft">
        {test ? `Tested on ${dateTime(test.at)} by ${test.run_by}.` : "Not tested yet."}
        {test?.shipped && " This result came with CLEM. It was not measured on this computer."}
      </p>
      {test?.note && <p className="small">{test.note}</p>}
      {may && (
        <div className="row">
          <Button disabled={running !== null || send.isPending} onClick={() => send.mutate(() => proofApi.run(kind))}>
            {mine ? "Testing…" : test?.status === "stopped" ? "Go on with the test" : "Run the test"}
          </Button>
          <span className="small soft">{help}</span>
        </div>
      )}
      <Problem error={send.error} />
    </div>
  );
}
