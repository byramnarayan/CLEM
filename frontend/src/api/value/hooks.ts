import { useQuery } from "@tanstack/react-query";
import { valueApi } from "./requests";

export const useValue = (day = "") => useQuery({ queryKey: day ? ["value", day] : ["value"], queryFn: () => valueApi.view(day) });
