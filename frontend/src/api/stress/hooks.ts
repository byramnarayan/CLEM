import { useMutation, useQuery } from "@tanstack/react-query";
import { stressApi } from "./requests";

export const useStress = () => useQuery({ queryKey: ["stress"], queryFn: stressApi.view });
export const useSavedRun = (id: number) =>
  useQuery({ queryKey: ["stress-run", id], queryFn: () => stressApi.savedRun(id) });
/** Nothing is saved, so the other screens do not refresh. */
export const useTry = () => useMutation({ mutationFn: stressApi.tryProblems });
