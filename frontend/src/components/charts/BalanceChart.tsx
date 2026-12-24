import { type PointerEvent, useState } from "react";
import type { AccountView } from "@/api/position/types";
import { money, time } from "@/lib/format";
import { linear, ticks } from "./scale";
import "./charts.css";

const WIDTH = 760;
const HEIGHT = 250;
const EDGE = { left: 62, right: 26, top: 26, bottom: 26 };
const HOUR = 3_600_000;

/** The balance so far (solid) and the plan if late money does not come (dashed). */
export function BalanceChart({ account, now }: { account: AccountView; now: string }) {
  const [hover, setHover] = useState<number | null>(null);
  const nowMs = new Date(now).getTime();
  const past = account.past.map((p) => ({ t: new Date(p.at).getTime(), v: p.balance }));
  const planned = account.planned.map((p) => ({ t: new Date(p.at).getTime(), v: p.balance }));
  const start = past[0].t;
  const end = Math.max(start + 10 * HOUR, nowMs);
  const values = [...past, ...planned].map((p) => p.v);
  const low = Math.min(0, ...values), high = Math.max(0, ...values);
  const room = (high - low || 1) * 0.08;
  const x = linear([start, end], [EDGE.left, WIDTH - EDGE.right]);
  const y = linear([low - room, high + room], [HEIGHT - EDGE.bottom, EDGE.top]);
  const step = (points: { t: number; v: number }[]) =>
    points.map((p, i) => (i === 0 ? `M${x(p.t)},${y(p.v)}` : `H${x(p.t)}V${y(p.v)}`)).join("");
  const last = planned[planned.length - 1];
  const lowest = planned.reduce((a, b) => (b.v < a.v ? b : a));

  const labelLeft = x(lowest.t) > EDGE.left + 120; // left of the point, where the plan line does not run

  function move(event: PointerEvent<SVGSVGElement>) {
    const box = event.currentTarget.getBoundingClientRect();
    const t = start + ((((event.clientX - box.left) / box.width) * WIDTH - EDGE.left) / (WIDTH - EDGE.left - EDGE.right)) * (end - start);
    setHover(Math.min(Math.max(t, start), end));
  }
  const line = hover === null ? null : hover <= nowMs ? past : planned;
  const at = line && hover !== null ? (line.filter((p) => p.t <= hover).pop() ?? line[0]) : null;

  return (
    <figure className="chart">
      <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} role="img" onPointerMove={move} onPointerLeave={() => setHover(null)}
        aria-label={`${account.name}: ${money(account.balance, account.currency)} now. Lowest planned balance ${money(lowest.v, account.currency)} at ${time(new Date(lowest.t).toISOString())}.`}>
        {low < 0 && <rect className="chart-below" x={EDGE.left} width={WIDTH - EDGE.left - EDGE.right} y={y(0)} height={HEIGHT - EDGE.bottom - y(0)} />}
        {ticks(low - room, high + room).map((v) => (
          <g key={v}>
            <line className={v === 0 ? "chart-zero" : "chart-grid"} x1={EDGE.left} x2={WIDTH - EDGE.right} y1={y(v)} y2={y(v)} />
            <text className="chart-text" x={EDGE.left - 8} y={y(v) + 4} textAnchor="end">{money(v, account.currency)}</text>
          </g>
        ))}
        {[0, 2, 4, 6, 8, 10].map((h) => (
          <text key={h} className="chart-text" x={x(start + h * HOUR)} y={HEIGHT - 6} textAnchor="middle">
            {time(new Date(start + h * HOUR).toISOString())}
          </text>
        ))}
        <line className="chart-now" x1={x(nowMs)} x2={x(nowMs)} y1={EDGE.top - 6} y2={HEIGHT - EDGE.bottom} />
        <text className="chart-text" x={x(nowMs)} y={EDGE.top - 11} textAnchor="middle">Now</text>
        <path className="chart-line" d={step(past)} />
        <path className="chart-line chart-plan" d={`${step(planned)}${last ? `H${x(end)}` : ""}`} />
        {lowest.v < 0 && (
          <g>
            <circle className="chart-short" cx={x(lowest.t)} cy={y(lowest.v)} r={5} />
            <text className="chart-strong" x={x(lowest.t) + (labelLeft ? -11 : 11)} y={y(lowest.v) + 4} textAnchor={labelLeft ? "end" : "start"}>
              {money(-lowest.v, account.currency)} short
            </text>
          </g>
        )}
        {at && hover !== null && (
          <g>
            <line className="chart-cross" x1={x(hover)} x2={x(hover)} y1={EDGE.top} y2={HEIGHT - EDGE.bottom} />
            <circle className="chart-dot" cx={x(hover)} cy={y(at.v)} r={4.5} />
          </g>
        )}
      </svg>
      {at && hover !== null && (
        <div className="chart-tip" style={{ left: `${(x(hover) / WIDTH) * 100}%` }}>
          <strong>{money(at.v, account.currency)}</strong> at {time(new Date(hover).toISOString())}
          {hover > nowMs && " (plan)"}
        </div>
      )}
      <figcaption className="chart-key small soft">
        <span><i className="key-line" /> Confirmed balance</span>
        <span><i className="key-line key-plan" /> Plan, if late money does not arrive</span>
        {low < 0 && <span><i className="key-below" /> Below zero</span>}
      </figcaption>
    </figure>
  );
}
