import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { plansApi, type Trial } from "./requests";

export const usePlans = () => useQuery({ queryKey: ["plans"], queryFn: plansApi.list });
export const useComparison = () => useQuery({ queryKey: ["plans", "compare"], queryFn: plansApi.compare });

/** The plan as it is, or with the switches of the person. The old plan stays visible while a new one loads. */
export const usePlan = (account: number, trial: Trial) => {
  const tried = trial.arrives.length + trial.missing.length > 0;
  return useQuery({
    queryKey: ["plan", account, trial], placeholderData: keepPreviousData,
    queryFn: () => (tried ? plansApi.whatIf(account, trial) : plansApi.one(account)),
  });
};
