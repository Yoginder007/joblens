const STROKE = 5;

/** A score from 0 to 100 as a ring that fills up. */
export default function ScoreRing({ value, size = 54 }: { value: number; size?: number }) {
  const center = size / 2;
  const circle = { cx: center, cy: center, r: center - STROKE / 2, fill: "none", strokeWidth: STROKE };
  const score = Math.round(Math.min(Math.max(value, 0), 100));
  return (
    <span role="img" aria-label={`Match ${score}%`} className="relative inline-flex shrink-0 items-center justify-center"
      style={{ width: size, height: size }}>
      <svg width={size} height={size} className="absolute inset-0 -rotate-90" aria-hidden>
        <circle {...circle} className="stroke-muted" />
        <circle {...circle} pathLength={100} strokeDasharray={`${Math.max(score, 2)} 100`} strokeLinecap="round"
          className="stroke-primary motion-safe:animate-fill" />
      </svg>
      <span aria-hidden className="text-xs font-bold tabular-nums text-foreground">{score}%</span>
    </span>
  );
}
