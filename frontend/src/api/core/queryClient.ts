import { QueryClient } from "@tanstack/react-query";
import { ApiError } from "./errors";

const refused = (error: Error) => error instanceof ApiError && error.status >= 400 && error.status < 500;

export const newQueryClient = () => new QueryClient({
  defaultOptions: {
    queries: {
      // The backend tells us when something changes, so we do not need to ask again and again.
      staleTime: 60_000,
      refetchOnWindowFocus: false,
      // Asking again helps when the backend was away for a moment. It does not help when it said no.
      retry: (times, error) => times < 2 && !refused(error),
    },
  },
});
