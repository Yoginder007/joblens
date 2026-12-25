"use client";

import { useSyncExternalStore } from "react";

const never = () => () => {};

/** False in the prepared page and true right after. What the visitor's browser knows
 * (address, theme, login) can't be in a page that is the same for everybody. */
export function useHydrated(): boolean {
  return useSyncExternalStore(never, () => true, () => false);
}
