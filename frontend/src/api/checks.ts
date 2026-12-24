import { useQuery } from "@tanstack/react-query";
import { get } from "./client";

export interface CheckAnswer {
  key: string; name: string; why: string; state: "pass" | "fail" | "not_checked"; looked_at: string;
  records: string[]; not_seen: string[]; checked_at: string;
}

export const useChecks = () =>
  useQuery({ queryKey: ["checks"], queryFn: () => get<{ now: string | null; checks: CheckAnswer[] }>("/checks") });
