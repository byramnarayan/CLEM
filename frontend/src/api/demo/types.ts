/** Shapes that match backend/app/api/routes/demo.py. */
export interface DemoView {
  now: string; running: boolean; speed: number; broken_feeds: string[]; shortcuts: string[];
  /** Only in demo mode. */
  can_reset: boolean;
  buttons: { name: string; label: string; help: string }[];
}
