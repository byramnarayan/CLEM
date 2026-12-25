/**
 * File:    src/features/facts/services/useAddress.ts
 * Feature: facts
 * Purpose: Keeps the open tab, the filters and the open entry in the web address, so a view can be shared.
 */
import { useSearchParams } from "next/navigation";

export function useAddress() {
  const params = useSearchParams();
  /** An empty text removes the value. Next.js sees this change and draws the page again. */
  function set(changes: Record<string, string>) {
    const next = new URLSearchParams(window.location.search);
    for (const [name, text] of Object.entries(changes)) {
      if (text) next.set(name, text);
      else next.delete(name);
    }
    window.history.replaceState(null, "", `${window.location.pathname}?${next}`);
  }
  return { params, set };
}
