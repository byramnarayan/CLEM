import { get } from "@/api/core/client";
import type { ValueView } from "./types";

export const valueApi = {
  view: (day = "") => get<ValueView>(`/value${day && `?day=${day}`}`),
};
