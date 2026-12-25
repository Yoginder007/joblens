"use client";

import { useId, type ReactNode } from "react";

export const LABEL = "block text-[11px] font-semibold uppercase tracking-wider text-muted-foreground";

interface ChoicesProps {
  label: string;
  /** Small words beside the label. */
  note?: string;
  choices: { value: string; label: string; jobs?: number }[];
  chosen: string[];
  onPress: (value: string) => void;
  /** A button before the others, for "any" or "all". */
  first?: { label: string; on: boolean; onPress: () => void };
  children?: ReactNode;
}

/** A filter as a row of buttons, each with the number of jobs behind it. */
export default function Choices({ label, note, choices, chosen, onPress, first, children }: ChoicesProps) {
  const id = useId();
  return (
    <div role="group" aria-labelledby={id}>
      <p className="mb-2">
        <span id={id} className={`${LABEL} inline`}>{label}</span>
        {note && <span className="text-xs text-muted-foreground"> · {note}</span>}
      </p>
      <div className="flex flex-wrap gap-2">
        {first && <Chip {...first} />}
        {choices.map(({ value, label, jobs }) => (
          <Chip key={value} label={label} jobs={jobs} on={chosen.includes(value)} onPress={() => onPress(value)} />
        ))}
      </div>
      {children}
    </div>
  );
}

function Chip({ label, jobs, on, onPress }: { label: string; jobs?: number; on: boolean; onPress: () => void }) {
  return (
    <button type="button" aria-pressed={on} onClick={onPress}
      className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-xs font-semibold outline-none transition-colors focus-visible:ring-3 focus-visible:ring-ring/50 ${
        on ? "border-primary bg-primary text-primary-foreground"
           : "border-border bg-background text-muted-foreground hover:bg-muted hover:text-foreground"
      }`}>
      {label}
      {jobs !== undefined && (
        <span className="text-[10px] font-medium tabular-nums">{jobs}<span className="sr-only"> jobs</span></span>
      )}
    </button>
  );
}
