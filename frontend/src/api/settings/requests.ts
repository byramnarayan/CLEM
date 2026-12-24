import { get, post } from "@/api/core/client";
import type { SettingsView } from "./types";

export const settingsApi = {
  view: () => get<SettingsView>("/settings"),
  askChange: (change: { key: string; value: string; reason: string }) => post("/settings/changes", change),
  answerChange: (id: number, approve: boolean) => post(`/settings/changes/${id}/answer`, { approve }),
};
