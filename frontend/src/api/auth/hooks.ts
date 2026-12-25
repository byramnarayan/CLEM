import { useQuery } from "@tanstack/react-query";
import { authApi } from "./requests";

/** The demo people of the sign-in screen. A live system refuses this, and then a person types an email. */
export const usePeople = (enabled = true) => useQuery({ queryKey: ["people"], queryFn: authApi.people, staleTime: Infinity, retry: false, enabled });

export const usePeopleList = (enabled = true) => useQuery({ queryKey: ["people-list"], queryFn: authApi.list, enabled });
