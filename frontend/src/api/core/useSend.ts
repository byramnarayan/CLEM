import { useMutation, useQueryClient } from "@tanstack/react-query";

/** Sends a change, then refreshes every screen. Use: send.mutate(() => casesApi.accept(id)) */
export function useSend<T = unknown>(onDone?: (answer: T) => void) {
  const queries = useQueryClient();
  return useMutation({
    mutationFn: (request: () => Promise<T>) => request(),
    onSuccess: async (answer) => {
      onDone?.(answer);
      await queries.invalidateQueries();
    },
  });
}
