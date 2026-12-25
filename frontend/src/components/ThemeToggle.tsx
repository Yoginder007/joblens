"use client";

import { useTheme } from "next-themes";
import { useHydrated } from "@/lib/useHydrated";
import Icon from "./Icon";

export default function ThemeToggle() {
  const { resolvedTheme, setTheme } = useTheme();
  if (!useHydrated()) return <span className="size-9" />; // only the browser knows the theme
  const dark = resolvedTheme === "dark";
  return (
    <button type="button" aria-label={dark ? "Switch to light mode" : "Switch to dark mode"} onClick={() => setTheme(dark ? "light" : "dark")}
      className="flex size-9 items-center justify-center rounded-xl border border-border bg-background text-foreground transition-colors hover:bg-muted">
      <Icon key={resolvedTheme} name={dark ? "moon" : "sun"} className="size-4 motion-safe:animate-enter" />
    </button>
  );
}
