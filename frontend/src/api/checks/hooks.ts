import { useQuery } from "@tanstack/react-query";
import { checksApi } from "./requests";

export const useChecks = () => useQuery({ queryKey: ["checks"], queryFn: checksApi.view });
