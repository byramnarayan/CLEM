/** Shapes that match backend/app/api/routes/demo.py. */
export type DemoDayName = "usual" | "two_late";

export interface DemoView {
  now: string; running: boolean; speed: number; broken_feeds: string[]; shortcuts: string[];
  /** Demo mode. Without it nobody can use the demo controls, and there are no buttons. */
  can_reset: boolean;
  days: { id: DemoDayName; name: string; help: string }[];
  buttons: { name: string; label: string; help: string }[];
}
