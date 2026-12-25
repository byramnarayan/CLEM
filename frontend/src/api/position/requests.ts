import { get } from "@/api/core/client";
import type { EarlierPosition, PositionView } from "./types";

export const positionApi = {
  earlier: (day: string) => get<EarlierPosition>(`/position/${day}`),
  view: () => get<PositionView>("/position"),
};
