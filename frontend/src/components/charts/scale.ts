export function linear(from: [number, number], to: [number, number]) {
  const size = from[1] - from[0] || 1;
  return (value: number) => to[0] + ((value - from[0]) / size) * (to[1] - to[0]);
}

/** Round numbers for the axis, such as -2M, 0, 2M, 4M. */
export function ticks(low: number, high: number, count = 5): number[] {
  const rough = (high - low || 1) / count;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].map((n) => n * power).find((n) => n >= rough) ?? 10 * power;
  const found: number[] = [];
  for (let v = Math.ceil(low / step) * step; v <= high + step / 1e6; v += step) found.push(Math.abs(v) < step / 1e6 ? 0 : v);
  return found;
}
