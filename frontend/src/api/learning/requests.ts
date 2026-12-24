import { get, post } from "@/api/core/client";
import type { LearningView } from "./types";

export const learningApi = {
  view: () => get<LearningView>("/learning"),
  loadPractice: () => post("/learning/practice"),
  train: () => post("/learning/train"),
  approveModel: (id: number) => post(`/learning/models/${id}/approve`),
  switchBack: () => post("/learning/rollback"),
  answerLimit: (id: number, approve: boolean) => post(`/learning/limits/${id}/answer`, { approve }),
};
