import { get, post } from "@/api/core/client";
import type { UploadAnswer } from "@/api/feeds/types";
import type { ReferenceKind, ReferenceView, SettingsView } from "./types";

export const settingsApi = {
  view: () => get<SettingsView>("/settings"),
  askChange: (change: { key: string; value: string; reason: string }) => post("/settings/changes", change),
  answerChange: (id: number, approve: boolean) => post(`/settings/changes/${id}/answer`, { approve }),
  reference: () => get<ReferenceView>("/settings/reference"),
  addReference: (kind: ReferenceKind, values: Record<string, string>) => post<UploadAnswer>("/settings/reference", { kind, values }),
  /** These past entries were this payout, so the forecast leaves them out. */
  cleanPast: (payout: number, days: string[]) => post<{ cleaned: number }>(`/settings/payouts/${payout}/clean`, { days }),
  answerReference: (ids: number[], approve: boolean, reason: string) =>
    post<{ answered: number }>("/settings/reference/answer", { ids, approve, reason }),
};
