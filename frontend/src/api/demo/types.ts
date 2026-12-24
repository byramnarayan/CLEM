/** Shapes that match backend/app/api/routes/demo.py. */
export interface DemoView {
  now: string; running: boolean; speed: number; broken_feeds: string[]; shortcuts: string[];
  buttons: { name: string; label: string; help: string }[];
}
