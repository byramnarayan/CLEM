import { get } from "@/api/core/client";
import type { PositionView } from "./types";

export const positionApi = {
  view: () => get<PositionView>("/position"),
};
