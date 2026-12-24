import { useQuery } from "@tanstack/react-query";
import { valueApi } from "./requests";

export const useValue = () => useQuery({ queryKey: ["value"], queryFn: valueApi.view });
