import { useMutation, useQuery } from "@tanstack/react-query";
import { casesApi } from "./requests";

/** `day` is an earlier day of a live system. */
export const useCases = (day = "") => useQuery({ queryKey: day ? ["cases", day] : ["cases"], queryFn: () => casesApi.list(day) });
export const useCase = (id: number) => useQuery({ queryKey: ["case", id], queryFn: () => casesApi.one(id) });
export const useCardCheck = (id: number, version: number) =>
  useQuery({ queryKey: ["check", id, version], queryFn: () => casesApi.checkCard(id, version) });

/** Nothing is saved, so the other screens do not refresh. */
export const useWhatIf = (id: number, version: number) =>
  useMutation({ mutationFn: (numbers: { chance_not_arriving: number; cost_of_failing: number }) => casesApi.whatIf(id, version, numbers) });
