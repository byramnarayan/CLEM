import { get } from "@/api/core/client";
import type { ValueView } from "./types";

export const valueApi = {
  view: () => get<ValueView>("/value"),
};
