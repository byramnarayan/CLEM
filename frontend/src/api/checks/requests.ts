import { get } from "@/api/core/client";
import type { ChecksView } from "./types";

export const checksApi = {
  view: () => get<ChecksView>("/checks"),
};
