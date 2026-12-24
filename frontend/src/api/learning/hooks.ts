import { useQuery } from "@tanstack/react-query";
import { learningApi } from "./requests";

export const useLearning = () => useQuery({ queryKey: ["learning"], queryFn: learningApi.view });
