import { useQuery } from "@tanstack/react-query";
import { settingsApi } from "./requests";

export const useSettings = () => useQuery({ queryKey: ["settings"], queryFn: settingsApi.view });

export const useReference = () => useQuery({ queryKey: ["reference"], queryFn: settingsApi.reference });
