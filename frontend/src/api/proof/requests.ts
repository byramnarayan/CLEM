import { get, post } from "@/api/core/client";
import type { CovariateView, ProofView } from "./types";

export const proofApi = {
  view: () => get<ProofView>("/proof"),
  covariates: () => get<CovariateView>("/proof/covariates"),
  setPayDays: (days: number[]) => post("/proof/pay-days", { days }),
  testCovariates: (account: number) => post(`/proof/covariates/${account}/test`),
  askCovariates: (account: number, turn_on: boolean, reason: string) => post(`/proof/covariates/${account}/ask`, { turn_on, reason }),
  answerCovariates: (account: number, approve: boolean, reason: string) => post(`/proof/covariates/${account}/answer`, { approve, reason }),
  run: (kind: "forecast" | "agent") => post(`/proof/${kind}/run`),
};
