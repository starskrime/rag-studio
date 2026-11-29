import { useSyncExternalStore } from "react";

/** Width at which the permanent sidebar and the resizable split pane take over. */
export const WIDE_QUERY = "(min-width: 1280px)";

export function useMediaQuery(query: string): boolean {
  return useSyncExternalStore(
    (notify) => {
      const list = window.matchMedia(query);
      list.addEventListener("change", notify);
      return () => list.removeEventListener("change", notify);
    },
    () => window.matchMedia(query).matches,
    () => false,
  );
}
