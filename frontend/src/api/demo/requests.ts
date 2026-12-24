import { get, post } from "@/api/core/client";
import type { DemoView } from "./types";

export const demoApi = {
  view: () => get<DemoView>("/demo"),
  jump: (to: { minutes: number } | { to: string }) => post("/demo/jump", to),
  run: (clock: { running: boolean; speed?: number }) => post("/demo/run", clock),
  play: (button: string) => post(`/demo/play/${button}`),
  reset: () => post("/demo/reset"),
};
