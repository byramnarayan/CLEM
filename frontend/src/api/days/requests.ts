import { get } from "@/api/core/client";
import type { DaysView } from "./types";

export const daysApi = {
  view: () => get<DaysView>("/days"),
};
