import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";

/** Refreshes the screens when the backend says that something changed. */
export function useLiveUpdates() {
  const queries = useQueryClient();
  useEffect(() => {
    let source: EventSource | null = null;
    function open() {
      source?.close();
      source = new EventSource("/api/live");
      let first = true;
      source.onmessage = () => {
        if (!first) void queries.invalidateQueries();
        first = false;
      };
    }
    const close = () => source?.close();
    // A browser keeps only six connections. A page that was left must give its connection back at once.
    const back = (event: PageTransitionEvent) => {
      if (!event.persisted) return;
      open();
      void queries.invalidateQueries();
    };
    open();
    window.addEventListener("pagehide", close);
    window.addEventListener("pageshow", back);
    return () => {
      close();
      window.removeEventListener("pagehide", close);
      window.removeEventListener("pageshow", back);
    };
  }, [queries]);
}
