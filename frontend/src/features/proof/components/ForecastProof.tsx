/**
 * File:    src/features/proof/components/ForecastProof.tsx
 * Feature: proof
 * Moved:   from src/features/proof/ForecastProof.tsx. Only the imports changed.
 */
import type { ProofView } from "@/api/proof/types";
import { Badge } from "@/components/ui/Badge";
import { Panel } from "@/components/ui/Panel";
import { percent } from "@/lib/format";
import { TestHead } from "./TestHead";
import { modelName, rangeVerdict } from "../services/words";

export function ForecastProof({ test, running }: { test: ProofView["forecast"]; running: string | null }) {
  const models = test?.result.models ?? [];
  const best = Math.min(...models.map((m) => m.score));
  return (
    <Panel title="Forecast of unplanned cash">
      <div className="stack">
        <TestHead kind="forecast" test={test} running={running} help="It takes about a minute." />
        {test && models.length > 0 && (
          <>
            <div className="scroll-x">
              <table>
                <thead>
                  <tr>
                    <th>Model</th><th className="number">Error score (lower is better)</th>
                    {models[0]!.by_time.map((t) => <th key={t.known_until} className="number">{t.known_until}</th>)}
                    <th>Real cash was inside its range</th>
                  </tr>
                </thead>
                <tbody>
                  {models.map((m) => {
                    const verdict = rangeVerdict(m.inside_range);
                    return (
                      <tr key={m.name}>
                        <td><strong>{modelName(m.name)}</strong></td>
                        <td className="number">{m.score.toLocaleString("en-US")} {models.length > 1 && m.score === best && <Badge tone="green">Best</Badge>}</td>
                        {m.by_time.map((t) => <td key={t.known_until} className="number">{t.score.toLocaleString("en-US")}</td>)}
                        <td>{percent(m.inside_range)} <Badge tone={verdict.tone}>{verdict.words}</Badge></td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <p className="small soft">
              {test.result.examples} forecasts on past days that the models had not seen. The error score grows when the forecast is far from the real
              cash, and when its range is wrong. The range should hold the real cash 80% of the time.
            </p>
          </>
        )}
      </div>
    </Panel>
  );
}
