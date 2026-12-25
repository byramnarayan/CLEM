/** The second guided story: two late receipts, one plan, one decision. It also runs without the AI. */
import type { AccountPlan, PlansView } from "@/api/plans/types";
import { firstRisk, largestLate } from "@/features/decision/services/ranking";
import { money, time } from "@/lib/format";
import { decideWithTwoPeople, findCase, moveClockTo, type Tools } from "./actions";
import type { Step } from "./steps";
import { twoPeopleDecide } from "./story";

export const FIRST = "EXT-1001", PAID_SHORT = "EXT-1002", BIG_PAYMENT = "EXT-2001";
const ACCOUNT = "CUSTODY-USD-1";
const BANK = "Northgate Custody";

function planOf(view: PlansView): AccountPlan {
  const found = view.plans.find((p) => p.payments.some((x) => x.reference === BIG_PAYMENT));
  if (!found) throw new Error("The payment of this story has already left. Please start the guide again.");
  return found;
}

export function twoAreLate(plan: AccountPlan): string {
  const payment = plan.payments.find((p) => p.reference === BIG_PAYMENT)!;
  return `Two receipts are late, ${plan.late.map((r) => money(r.amount, plan.currency)).join(" and ")}. If both stay away, the ` +
    `${money(payment.amount, plan.currency)} payment at ${time(payment.due_at)} is ${money(payment.shortfall, plan.currency)} short. ` +
    `CLEM makes one plan for both: "${payment.headline}".`;
}

export function riskBeforeSize(view: PlansView): string {
  const [first] = view.plans;
  const largest = [...view.plans].sort((a, b) => largestLate(b) - largestLate(a))[0];
  if (!first || !firstRisk(first) || largest === first) return "CLEM puts the payment at risk first.";
  return `The largest late receipt, ${money(largestLate(largest), largest.currency)}, is on ${largest.account}. No payment needs it today, ` +
    `so CLEM puts ${first.account} first.`;
}

/** One line of a bank file, as the bank would send it. */
export function creditFile(number: string, reference: string, amount: string, now: string): string {
  return `<Document><BkToCstmrDbtCdtNtfctn><Ntfctn><Id>${number}</Id><Acct><Id><Othr><Id>${ACCOUNT}</Id></Othr></Id></Acct>` +
    `<Ntry><Amt Ccy="USD">${amount}</Amt><CdtDbtInd>CRDT</CdtDbtInd><Sts><Cd>BOOK</Cd></Sts><BookgDt><DtTm>${now}</DtTm></BookgDt>` +
    `<AcctSvcrRef>${number}</AcctSvcrRef><NtryDtls><TxDtls><Refs><EndToEndId>${reference}</EndToEndId></Refs></TxDtls></NtryDtls></Ntry>` +
    `</Ntfctn></BkToCstmrDbtCdtNtfctn></Document>`;
}

/** The data owner loads the file. Loading the same file again changes nothing. */
async function bankSends(tools: Tools, number: string, reference: string, amount: string) {
  if (!tools.switchTo) throw new Error("The guide needs to change person. Please sign out, sign in and start the guide again.");
  await tools.switchTo("dataowner");
  const { now } = await tools.api.demo();
  await tools.api.sendBankFile({ format: "camt.054", source: BANK, text: creditFile(number, reference, amount, now) });
  const { entries } = await tools.api.entries(new URLSearchParams({ search: reference, state: "all" }).toString());
  const entry = entries.find((e) => e.reference === reference);
  if (!entry) throw new Error("The bank entry was not found. Please try again.");
  return entry;
}

export const TWO_LATE_STEPS: Step[] = [
  {
    title: "Two receipts are late", button: "Start the guide",
    run: async (tools) => {
      await tools.api.reset("two_late");
      await moveClockTo(tools, "13:15");
      const plan = planOf(await tools.api.plans());
      tools.open(`/plans/${plan.account_id}`);
      return { sentence: twoAreLate(plan) };
    },
  },
  {
    title: "Risk comes before size", button: "Next: which one first?",
    run: async (tools) => {
      const view = await tools.api.plans();
      tools.open("/");
      return { sentence: riskBeforeSize(view) };
    },
  },
  {
    title: "Two people decide once", button: "Next: ask and approve at 13:30",
    run: async (tools) => {
      await moveClockTo(tools, "13:30");
      const found = await decideWithTwoPeople(tools, FIRST);
      tools.open(`/cases/${found.id}`);
      return { sentence: `${twoPeopleDecide(found)} This one decision covers both cases.`, caseId: found.id };
    },
  },
  {
    title: "The bank confirms", button: "Next: move to 14:05",
    run: async (tools) => {
      await moveClockTo(tools, "14:05");
      const found = await findCase(tools, FIRST);
      const paid = found.payments.find((p) => p.reference === BIG_PAYMENT);
      if (paid?.result !== "settled") throw new Error("The bank has not confirmed the payment yet. Please try again.");
      tools.open(`/cases/${found.id}`);
      return { sentence: `The money came and the ${money(paid.amount, found.currency)} payment left on time. Now both cases can be closed.`, caseId: found.id };
    },
  },
  {
    title: "The bank sends too much", button: "Next: $50M for a $5M receipt",
    run: async (tools) => {
      const entry = await bankSends(tools, "GUIDE-50", FIRST, "50000000");
      tools.open(`/feeds?tab=entries&entry=${entry.id}`);
      return { sentence: `CLEM uses only the ${money(entry.amount - entry.excess, entry.currency)} that it expected. It holds ${money(entry.excess, entry.currency)} until a person decides.` };
    },
  },
  {
    title: "A bank keeps a small fee", button: "Next: a receipt that is $25 short",
    run: async (tools) => {
      const entry = await bankSends(tools, "GUIDE-25", PAID_SHORT, "10999975");
      const charge = entry.matches[0]?.charge ?? 0;
      tools.open(`/feeds?tab=entries&entry=${entry.id}`);
      return { sentence: `The receipt is ${money(charge, entry.currency)} short. CLEM books that as a bank charge, so no false late case opens.` };
    },
  },
  {
    title: "The same result everywhere", button: "Next: see the result",
    run: async (tools) => {
      const found = await findCase(tools, FIRST);
      const { cases } = await tools.api.value();
      const counted = cases.filter((c) => c.payment === BIG_PAYMENT && c.counted_with === null);
      tools.open("/value");
      return { sentence: `Two cases, but the payment is counted ${counted.length === 1 ? "once" : `${counted.length} times`}. The fix cost ${money(counted[0]?.cost_of_fix ?? 0)}, and missing the payment would have cost ${money(counted[0]?.cost_if_missed ?? 0)}.`, caseId: found.id };
    },
  },
];
