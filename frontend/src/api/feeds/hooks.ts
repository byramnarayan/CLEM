import { useQuery } from "@tanstack/react-query";
import { feedsApi } from "./requests";

export const useFeeds = () => useQuery({ queryKey: ["feeds"], queryFn: feedsApi.view });
