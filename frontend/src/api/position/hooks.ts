import { useQuery } from "@tanstack/react-query";
import { positionApi } from "./requests";

export const usePosition = () => useQuery({ queryKey: ["position"], queryFn: positionApi.view });

export const useEarlierPosition = (day: string) => useQuery({ queryKey: ["position", day], queryFn: () => positionApi.earlier(day) });
