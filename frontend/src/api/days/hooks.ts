import { useQuery } from "@tanstack/react-query";
import { daysApi } from "./requests";

/** Only a live system needs it. Its clock goes on by itself, so it is read again every half minute. */
export const useDays = (live: boolean) => useQuery({ queryKey: ["days"], queryFn: daysApi.view, enabled: live, refetchInterval: 30_000 });
