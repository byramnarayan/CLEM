/** The six steps of the first guided demo. Add, remove or reorder steps here. */
import { NO_PROBLEMS } from "@/api/stress/requests";
import { decideWithTwoPeople, findCase, moveClockTo, type Tools } from "./actions";
import { clemAdvises, dayStarts, ifMoneyIsLate, moneyIsLate, RECEIPT, theResult, twoPeopleDecide } from "./story";

export interface StepResult { sentence: string; caseId?: number }
export interface Step { title: string; button: string; run: (tools: Tools) => Promise<StepResult> }

export const STEPS: Step[] = [
  {
    title: "The day starts", button: "Start the guide",
    run: async (tools) => {
      await tools.api.reset();
      const { accounts } = await tools.api.position();
      tools.open("/position");
      return { sentence: dayStarts(accounts) };
    },
  },
  {
    title: "Test a bad day", button: "Next: what if the money is late?",
    run: async (tools) => {
      const { result } = await tools.api.tryProblems({ ...NO_PROBLEMS, late_receipts: [RECEIPT] });
      tools.open(`/stress?late=${RECEIPT}`);
      return { sentence: ifMoneyIsLate(result) };
    },
  },
  {
    title: "The money is late", button: "Next: move to 13:30",
    run: async (tools) => {
      await moveClockTo(tools, "13:30");
      const found = await findCase(tools);
      tools.open(`/cases/${found.id}`);
      return { sentence: moneyIsLate(found), caseId: found.id };
    },
  },
  {
    title: "CLEM explains and advises", button: "Next: move to 14:00",
    run: async (tools) => {
      await moveClockTo(tools, "14:00");
      const found = await findCase(tools);
      tools.open(`/cases/${found.id}`);
      return { sentence: clemAdvises(found), caseId: found.id };
    },
  },
  {
    title: "Two people decide", button: "Next: ask and approve",
    run: async (tools) => {
      const found = await decideWithTwoPeople(tools);
      tools.open(`/cases/${found.id}`);
      return { sentence: twoPeopleDecide(found), caseId: found.id };
    },
  },
  {
    title: "The result", button: "Next: see the result",
    run: async (tools) => {
      const found = await findCase(tools);
      await moveClockTo(tools, "14:35");
      const { cases } = await tools.api.value();
      tools.open("/value");
      return { sentence: theResult(cases.find((c) => c.id === found.id)), caseId: found.id };
    },
  },
];
