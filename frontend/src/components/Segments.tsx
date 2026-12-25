"use client";

interface SegmentsProps<T extends string> {
  label: string;
  choices: readonly { value: T; label: string }[];
  chosen: T;
  onChoose: (value: T) => void;
}

/** One of a few choices, side by side. */
export default function Segments<T extends string>({ label, choices, chosen, onChoose }: SegmentsProps<T>) {
  return (
    <div role="group" aria-label={label} className="flex items-center gap-1 text-xs">
      <span aria-hidden className="mr-1 text-muted-foreground">{label}</span>
      {choices.map(({ value, label }) => (
        <button key={value} type="button" aria-pressed={value === chosen} onClick={() => onChoose(value)}
          className={`rounded-md px-2.5 py-1.5 font-semibold outline-none transition-colors focus-visible:ring-3 focus-visible:ring-ring/50 ${
            value === chosen ? "bg-secondary text-secondary-foreground" : "text-muted-foreground hover:text-foreground"
          }`}>
          {label}
        </button>
      ))}
    </div>
  );
}
