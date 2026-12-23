import "./charts.css";

const GROUPS: [string, number, number][] = [
  ["On time to 30 min", -Infinity, 30], ["31 to 60 min", 30, 60], ["61 to 90 min", 60, 90], ["More than 90 min", 90, Infinity],
];

/** How late this bank's past receipts were. */
export function DelayChart({ delays, waited }: { delays: number[]; waited: number }) {
  const counts = GROUPS.map(([, low, high]) => delays.filter((d) => d > low && d <= high).length);
  const most = Math.max(...counts, 1);
  return (
    <div className="bars">
      {GROUPS.map(([name, , high], i) => {
        const ruledOut = high <= waited;
        return (
          <div key={name} className={`bar-row${ruledOut ? " bar-out" : ""}`} title={`${name}: ${counts[i]} of ${delays.length} past receipts`}>
            <span className="small">{name}</span>
            <span className="bar-track"><span className="bar" style={{ width: `${(counts[i] / most) * 100}%` }} /></span>
            <span className="number small">{counts[i]}</span>
          </div>
        );
      })}
      <p className="small soft">
        {delays.length} past receipts.{waited > 30 ? " Faded rows can no longer happen today." : ""}
      </p>
    </div>
  );
}
