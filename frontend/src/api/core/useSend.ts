import { useMutation, useQueryClient } from "@tanstack/react-query";
import { ApiError } from "./errors";

/** Sends a change, then refreshes every screen. Use: send.mutate(() => casesApi.accept(id)) */
export function useSend<T = unknown>(onDone?: (answer: T) => void) {
  const queries = useQueryClient();
  return useMutation({
    mutationFn: (request: () => Promise<T>) => request(),
    onSuccess: async (answer) => {
      onDone?.(answer);
      await queries.invalidateQueries();
    },
    // A refused decision means that this screen is old, so it reads the current card.
    onError: (error) => (error instanceof ApiError && error.status === 409 ? queries.invalidateQueries() : undefined),
  });
}
