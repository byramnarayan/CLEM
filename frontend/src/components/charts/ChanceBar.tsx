import { percent, smallPercent } from "@/lib/format";
import "./charts.css";

interface Props { chance: number; low: number; high: number; breakEven: number | null }

/** The chance of a shortfall with its range, beside the point where acting starts to pay. */
export function ChanceBar({ chance, low, high, breakEven }: Props) {
  return (
    <div className="chance" role="img"
      aria-label={`Chance of a shortfall ${percent(chance)}, range ${percent(low)} to ${percent(high)}${breakEven === null ? "" : `, acting pays above ${smallPercent(breakEven)}`}`}>
      <div className="chance-track">
        <span className="chance-range" style={{ left: percent(low, 1), width: percent(Math.max(high - low, 0.004), 1) }} />
        <span className="chance-dot" style={{ left: percent(chance, 1) }} />
        {breakEven !== null && breakEven <= 1 && <span className="chance-even" style={{ left: percent(breakEven, 1) }} />}
      </div>
      <div className="row between small soft"><span>0%</span><span>100%</span></div>
      <div className="row small chance-key">
        <span><i className="key-dot" /> Most likely</span>
        <span><i className="key-range" /> Likely range</span>
        {breakEven !== null && <span><i className="key-even" /> Acting pays above {smallPercent(Math.min(breakEven, 1))}</span>}
      </div>
    </div>
  );
}
