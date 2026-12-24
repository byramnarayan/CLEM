const SIZE = 13;
const COLUMNS = 44;
const LOOSE_ROWS = 14;
const PAIR_ROWS = 7;

type Square = [x: number, y: number];

/** From 0 to 1, and the same on every visit. */
function noise(x: number, y: number): number {
  const n = Math.sin(x * 127.1 + y * 311.7) * 43758.5453;
  return n - Math.floor(n);
}

/** A few whole layers, not hundreds of squares, so the browser can move them cheaply. */
const LAYERS: Record<string, Square[]> = { "loose-1": [], "loose-2": [], "loose-3": [], pairs: [], exception: [] };
for (let y = 0; y < LOOSE_ROWS; y++) {
  for (let x = 0; x < COLUMNS; x++) {
    const n = noise(x, y);
    if (n < 0.36) LAYERS[`loose-${1 + Math.floor(n / 0.12)}`].push([x, y]);
  }
}
for (let row = 0; row < PAIR_ROWS; row++) {
  for (let x = 0; x < COLUMNS; x += 4) {
    const y = LOOSE_ROWS + 2 + row * 3;
    LAYERS[row === 3 && x === 28 ? "exception" : "pairs"].push([x + 0.5, y], [x + 1.5, y]);
  }
}

/** Decoration for the sign-in page: loose records above, matched pairs below, and one exception. */
export function PixelField() {
  return Object.entries(LAYERS).map(([name, squares]) => (
    <svg key={name} className={`pixels pixels-${name}`} viewBox={`0 0 ${COLUMNS * SIZE} ${(LOOSE_ROWS + PAIR_ROWS * 3) * SIZE}`}
      preserveAspectRatio="xMidYMid slice" aria-hidden>
      {squares.map(([x, y]) => <rect key={`${x}-${y}`} x={x * SIZE} y={y * SIZE} width="8" height="8" />)}
    </svg>
  ));
}
