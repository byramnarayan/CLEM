import { get, post } from "@/api/core/client";
import type { CardCheckAnswer, CaseDetail, CasesView, WhatIfAnswer } from "./types";

interface Proposed { card_version: number; plan_version?: number | null; option: string; reason: string }
/** The card version on the screen is always sent, so nobody approves something they did not see. */
interface Answered { card_version: number; plan_version?: number | null; approve: boolean; reason?: string }
interface LenderAnswer { paid: boolean; reason: string; contact: string }
interface Mark { critical: boolean; reason_code: string; reason: string }
interface Opinion { about: "advice" | "explanation"; useful: boolean; reason: string }

export const casesApi = {
  list: (day = "") => get<CasesView>(`/cases${day && `?day=${day}`}`),
  one: (id: number) => get<CaseDetail>(`/cases/${id}`),
  checkCard: (id: number, version: number) => get<CardCheckAnswer>(`/cases/${id}/cards/${version}/check`),
  whatIf: (id: number, version: number, numbers: { chance_not_arriving: number; cost_of_failing: number }) =>
    post<WhatIfAnswer>(`/cases/${id}/what-if?version=${version}`, numbers),

  // The decision: one person proposes, a different person answers.
  propose: (id: number, proposal: Proposed) => post(`/cases/${id}/propose`, proposal),
  answerProposal: (id: number, proposal: number, answer: Answered) => post(`/cases/${id}/proposals/${proposal}/answer`, answer),
  /** What the lender said about approved funding that no bank record shows. */
  answerLender: (id: number, funding: number, answer: LenderAnswer) => post(`/cases/${id}/funding/${funding}/answer`, answer),

  // The review.
  mark: (id: number, mark: Mark) => post(`/cases/${id}/mark`, mark),
  opinion: (id: number, opinion: Opinion) => post(`/cases/${id}/opinion`, opinion),
  confirm: (id: number) => post(`/cases/${id}/confirm`, { note: "" }),
  dismiss: (id: number, reason: string, reason_code: string) => post(`/cases/${id}/dismiss`, { reason, reason_code }),
  answerOpening: (id: number, answer: "yes" | "no" | "not_sure") => post(`/cases/${id}/opening-balance`, { answer }),
  answerDifference: (id: number, answer: "bank" | "clem", reason: string) => post(`/cases/${id}/opening-difference`, { answer, reason }),
  answerTwice: (id: number, same: boolean, reason: string) => post(`/cases/${id}/same-payout`, { same, reason }),
  /** The reason is needed for a no. */
  answerMatch: (match: number, approve: boolean, reason = "") => post(`/matches/${match}/answer`, { approve, reason }),
  investigate: (id: number) => post<{ started: boolean }>(`/cases/${id}/investigate`),
  finish: (id: number, note: string) => post(`/cases/${id}/finish`, { note }),
  accept: (id: number) => post(`/cases/${id}/accept`),

  /** An address for a download link. */
  reportUrl: (id: number) => `/api/cases/${id}/report`,
};
