import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { feedsApi } from "./requests";

export const useFeeds = () => useQuery({ queryKey: ["feeds"], queryFn: feedsApi.view });

/** The old rows stay visible while a new filter loads. */
export const useEntries = (filters: string) =>
  useQuery({ queryKey: ["entries", filters], queryFn: () => feedsApi.entries(filters), placeholderData: keepPreviousData });

export const useEntry = (id: number) => useQuery({ queryKey: ["entry", id], queryFn: () => feedsApi.entry(id) });

export const useStatements = () => useQuery({ queryKey: ["statements"], queryFn: feedsApi.statements });
