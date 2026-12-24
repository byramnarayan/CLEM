import "./ui.css";

/** Squares in a C, with one orange square: the exception. */
const SQUARES = [[1, 0], [2, 0], [3, 0], [0, 1], [0, 2], [0, 3], [1, 4], [2, 4], [3, 4], [1, 1], [1, 3]];

export function Logo() {
  return (
    <span className="logo display">
      <svg viewBox="0 0 24 24" aria-hidden>
        {SQUARES.map(([x, y]) => <rect key={`${x}-${y}`} x={x * 5} y={y * 5} width="4" height="4" fill="currentColor" />)}
        <rect x="15" y="10" width="4" height="4" fill="var(--exception)" />
      </svg>
      CLEM
    </span>
  );
}
