import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

/** Refreshes the screens when the backend says that something changed. */
export function useLiveUpdates() {
  const queries = useQueryClient();
  useEffect(() => {
    const source = new EventSource("/api/live");
    let first = true;
    source.onmessage = () => {
      if (!first) void queries.invalidateQueries();
      first = false;
    };
    return () => source.close();
  }, [queries]);
}
