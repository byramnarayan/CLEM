import { useQuery } from "@tanstack/react-query";
import { demoApi } from "./requests";

export const useDemo = () => useQuery({ queryKey: ["demo"], queryFn: demoApi.view });
