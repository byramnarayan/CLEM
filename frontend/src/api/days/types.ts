/** Shapes that match backend/app/worker/earlier.py. */
export interface DaysView {
  live: boolean; now: string; today: string;
  /** The first day that people can look at. */
  first: string | null;
  /** The last time in which CLEM did not run, when it was in the last day. */
  off: { from: string; to: string } | null;
}
