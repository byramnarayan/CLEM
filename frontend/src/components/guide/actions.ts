/** What the guide does for the person. Each action checks first, so "Try again" is always safe. */
import { casesApi } from "@/api/cases/requests";
import type { CaseDetail } from "@/api/cases/types";
import { demoApi } from "@/api/demo/requests";
import { feedsApi } from "@/api/feeds/requests";
import { plansApi } from "@/api/plans/requests";
import { positionApi } from "@/api/position/requests";
import { stressApi } from "@/api/stress/requests";
import { valueApi } from "@/api/value/requests";
import { time } from "@/lib/format";
import { RECEIPT } from "./story";

/** The only calls that the guide makes. */
export const guideApi = {
  demo: demoApi.view, jump: demoApi.jump, reset: demoApi.reset,
  position: positionApi.view, value: valueApi.view, tryProblems: stressApi.tryProblems,
  cases: casesApi.list, case: casesApi.one, propose: casesApi.propose, answerProposal: casesApi.answerProposal,
  plans: plansApi.list, sendBankFile: feedsApi.sendBankFile, entries: feedsApi.entries,
};

export interface Tools {
  api: typeof guideApi;
  switchTo: ((username: string) => Promise<void>) | null;
  open: (page: string) => void;
}

export async function moveClockTo(tools: Tools, clock: string): Promise<void> {
  const { now } = await tools.api.demo();
  if (time(now) < clock) await tools.api.jump({ to: clock });
}

/** The case about one late receipt. */
export async function findCase(tools: Tools, receipt = RECEIPT): Promise<CaseDetail> {
  const { cases } = await tools.api.cases();
  for (const row of cases.filter((c) => c.type === "late_receipt")) {
    const found = await tools.api.case(row.id);
    if (found.expected?.reference === receipt) return found;
  }
  throw new Error("The late payment case is not there. Please start the guide again.");
}

/** The treasurer asks and the checker approves. The server still refuses one person doing both. */
export async function decideWithTwoPeople(tools: Tools, receipt = RECEIPT): Promise<CaseDetail> {
  let found = await findCase(tools, receipt);
  const has = (status: string) => found.proposals.some((p) => p.status === status);
  if (has("approved")) return found;
  if (!tools.switchTo) {
    throw new Error("The guide needs to change person. The page was refreshed, so please sign out, sign in and start the guide again.");
  }
  if (!has("pending")) {
    const card = found.card;
    const option = card?.option ?? card?.options.find((o) => o.available)?.id;
    if (!card || !option) throw new Error("This card has no option to propose. Please start the guide again.");
    await tools.switchTo("treasurer");
    await tools.api.propose(found.id, { card_version: card.version, plan_version: found.plan_version, option, reason: "Guided demo." });
  }
  await tools.switchTo("checker");
  found = await findCase(tools, receipt);
  if (!found.can.answer || !found.card) throw new Error("There is no proposal to approve. Please try again.");
  await tools.api.answerProposal(found.id, found.can.answer, { card_version: found.card.version, plan_version: found.plan_version, approve: true });
  return findCase(tools, receipt);
}
