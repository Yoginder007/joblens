export default function Logo({ className = "" }: { className?: string }) {
  return (
    <span className={`flex shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground ${className}`}>
      <svg className="size-1/2" fill="none" viewBox="0 0 24 24" stroke="currentColor" strokeWidth={2} strokeLinecap="round" aria-hidden>
        <circle cx="11" cy="11" r="3" />
        <path d="M16.5 16.5L21 21" />
      </svg>
    </span>
  );
}
