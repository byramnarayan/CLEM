import { useQuery } from "@tanstack/react-query";
import { authApi } from "./requests";

export const usePeople = () => useQuery({ queryKey: ["people"], queryFn: authApi.people, staleTime: Infinity });
