"use client";

import { useTheme } from "next-themes";
import { useHydrated } from "@/lib/useHydrated";
import Icon from "./Icon";

/** To the other look. Back at the look of the device, the site follows the device again. */
export default function ThemeToggle() {
  const { resolvedTheme, systemTheme, setTheme } = useTheme();
  if (!useHydrated()) return <span className="size-9" />; // only the browser knows the theme
  const dark = resolvedTheme === "dark";
  const other = dark ? "light" : "dark";
  return (
    <button type="button" aria-label={`Switch to ${other} mode`} onClick={() => setTheme(other === systemTheme ? "system" : other)}
      className="flex size-9 items-center justify-center rounded-xl border border-border bg-background text-foreground transition-colors hover:bg-muted">
      <Icon key={resolvedTheme} name={dark ? "moon" : "sun"} className="size-4 motion-safe:animate-enter" />
    </button>
  );
}
