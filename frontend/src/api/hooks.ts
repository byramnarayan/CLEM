import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { get, post } from "./client";
import type { AccountView, CaseDetail, CaseRow, DemoView, FeedView, LearningView, ProofView, SettingsView, ValueView } from "./types";

export const useCases = () =>
  useQuery({ queryKey: ["cases"], queryFn: () => get<{ now: string; cases: CaseRow[] }>("/cases") });
export const useCase = (id: number) =>
  useQuery({ queryKey: ["case", id], queryFn: () => get<CaseDetail>(`/cases/${id}`) });
export const usePosition = () =>
  useQuery({ queryKey: ["position"], queryFn: () => get<{ now: string; accounts: AccountView[] }>("/position") });
export const useFeeds = () =>
  useQuery({ queryKey: ["feeds"], queryFn: () => get<{ now: string; feeds: FeedView[] }>("/feeds") });
export const useValue = () => useQuery({ queryKey: ["value"], queryFn: () => get<ValueView>("/value") });
export const useProof = () => useQuery({ queryKey: ["proof"], queryFn: () => get<ProofView>("/proof") });
export const useLearning = () =>
  useQuery({ queryKey: ["learning"], queryFn: () => get<LearningView>("/learning") });
export const useSettings = () =>
  useQuery({ queryKey: ["settings"], queryFn: () => get<SettingsView>("/settings") });
export const useDemo = () => useQuery({ queryKey: ["demo"], queryFn: () => get<DemoView>("/demo") });

/** Sends a change, then refreshes every screen. */
export function useSend<T = unknown>(onDone?: (answer: T) => void) {
  const queries = useQueryClient();
  return useMutation({
    mutationFn: ({ path, body }: { path: string; body?: unknown }) => post<T>(path, body),
    onSuccess: async (answer) => {
      onDone?.(answer);
      await queries.invalidateQueries();
    },
  });
}

/** Refreshes the screens when the server says that something changed. */
export function useLiveUpdates() {
  const queries = useQueryClient();
  useEffect(() => {
    const source = new EventSource("/api/live");
    let first = true;
    source.onmessage = () => {
      if (!first) void queries.invalidateQueries({ predicate: (q) => q.queryKey[0] !== "me" });
      first = false;
    };
    return () => source.close();
  }, [queries]);
}
