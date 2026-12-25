import type { TimePoint } from "@/api/plans/types";
import { money, time } from "@/lib/format";
import { linear, ticks } from "./scale";
import "./charts.css";

const WIDTH = 760;
const HEIGHT = 230;
const EDGE = { left: 62, right: 26, top: 16, bottom: 26 };

/** The rest of the day two ways: with the late money (solid) and without it (dashed). The table below has every figure. */
export function TimelineChart({ points, currency }: { points: TimePoint[]; currency: string }) {
  const values = points.flatMap((p) => [p.with_late, p.without_late]);
  const low = Math.min(0, ...values), high = Math.max(0, ...values);
  const room = (high - low || 1) * 0.08;
  const moments = points.map((p) => new Date(p.at).getTime());
  const start = moments[0], end = Math.max(moments[moments.length - 1], start + 3_600_000);
  const x = linear([start, end], [EDGE.left, WIDTH - EDGE.right]);
  const y = linear([low - room, high + room], [HEIGHT - EDGE.bottom, EDGE.top]);
  const line = (of: "with_late" | "without_late") =>
    points.map((p, i) => (i === 0 ? `M${x(moments[i])},${y(p[of])}` : `H${x(moments[i])}V${y(p[of])}`)).join("") + `H${x(end)}`;
  const lowest = points.reduce((a, b) => (b.without_late < a.without_late ? b : a));
  const planned = points.filter((p) => p.label !== "Now" && p.label !== "Unplanned cash, forecast");
  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img"
        aria-label={`Lowest balance without the late money: ${money(lowest.without_late, currency)} at ${time(lowest.at)}.`}>
        {low < 0 && <rect className="chart-below" x={EDGE.left} width={WIDTH - EDGE.left - EDGE.right} y={y(0)} height={HEIGHT - EDGE.bottom - y(0)} />}
        {ticks(low - room, high + room).map((v) => (
          <g key={v}>
            <line className={v === 0 ? "chart-zero" : "chart-grid"} x1={EDGE.left} x2={WIDTH - EDGE.right} y1={y(v)} y2={y(v)} />
            <text className="chart-text" x={EDGE.left - 8} y={y(v) + 4} textAnchor="end">{money(v, currency)}</text>
          </g>
        ))}
        {[0, 1, 2, 3, 4].map((n) => {
          const at = start + ((end - start) * n) / 4;
          return <text key={n} className="chart-text" x={x(at)} y={HEIGHT - 6} textAnchor="middle">{time(new Date(at).toISOString())}</text>;
        })}
        <path className="chart-line" d={line("with_late")} />
        <path className="chart-line chart-plan" d={line("without_late")} />
      </svg>
      <figcaption className="chart-key small soft">
        <span><i className="key-line" /> If all late money comes now</span>
        <span><i className="key-line key-plan" /> If no late money comes</span>
        {low < 0 && <span><i className="key-below" /> Below zero</span>}
      </figcaption>
      {planned.length > 0 && (
        <details>
          <summary>See every figure</summary>
          <div className="scroll-x">
            <table>
              <thead><tr><th>Time</th><th>What</th><th className="number">Amount</th><th className="number">With late money</th><th className="number">Without it</th></tr></thead>
              <tbody>{planned.map((p) => (
                <tr key={`${p.at} ${p.label}`}><td>{time(p.at)}</td><td>{p.label}</td><td className="number">{money(p.amount, currency)}</td>
                  <td className="number">{money(p.with_late, currency)}</td><td className="number">{money(p.without_late, currency)}</td></tr>
              ))}</tbody>
            </table>
          </div>
        </details>
      )}
    </figure>
  );
}
