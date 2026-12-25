"use client";

import { motion } from "framer-motion";
import type { MatchStatus } from "@/lib/useMatchFlow";
import Icon, { type IconName } from "./Icon";
import { Button } from "./ui/button";

interface ProcessingStateProps {
  status: MatchStatus;
  fileName: string;
  onCancel: () => void;
}

const STEPS: { label: string; icon: IconName }[] = [
  { label: "Uploading", icon: "upload" },
  { label: "Reading", icon: "file" },
  { label: "Comparing", icon: "idea" },
  { label: "Ready!", icon: "done" },
];
const STEP_OF: Record<MatchStatus, number> = {
  uploading: 0, pending: 1, processing: 1, failed: 1, embedding: 2, ready: 3,
};

/** The screen between "Find matching jobs" and the results. */
export default function ProcessingState({ status, fileName, onCancel }: ProcessingStateProps) {
  const current = STEP_OF[status];
  const done = status === "ready";

  return (
    <div className="flex flex-col items-center rounded-xl border border-border bg-card p-6 shadow-sm motion-safe:animate-enter sm:p-12">
      <div className="relative mb-8">
        <motion.div animate={{ scale: done ? 1 : [1, 1.06, 1] }} transition={{ repeat: done ? 0 : Infinity, duration: 2, ease: "easeInOut" }}
          className={`flex size-24 items-center justify-center rounded-3xl border ${
            done ? "border-emerald-500/30 bg-emerald-500/15 text-emerald-600 dark:text-emerald-400" : "border-border bg-muted text-foreground"}`}>
          <Icon key={current} name={STEPS[current].icon} className="size-12 motion-safe:animate-enter" />
        </motion.div>
        {!done && <span aria-hidden className="pointer-events-none absolute inset-0 rounded-3xl border-2 border-foreground/20 motion-safe:animate-ping" />}
      </div>

      <h1 className="mb-2 text-lg font-bold text-foreground">{done ? "Résumé read!" : "Working on your résumé"}</h1>
      <p className="mb-8 max-w-full truncate text-sm text-muted-foreground">{fileName}</p>
      <p role="status" className="sr-only">{STEPS[current].label}</p>

      <ol aria-hidden className="flex w-full max-w-md items-start">
        {STEPS.map(({ label }, i) => (
          <li key={label} className="relative flex flex-1 flex-col items-center gap-1.5">
            {i > 0 && (
              <span className="absolute right-1/2 top-4 mr-5 h-0.5 w-[calc(100%-2.5rem)] overflow-hidden rounded bg-muted">
                <span className="block h-full origin-left bg-primary transition-transform duration-700"
                  style={{ transform: `scaleX(${i <= current ? 1 : i === current + 1 ? 0.5 : 0})` }} />
              </span>
            )}
            <span className={`flex size-8 items-center justify-center rounded-full text-xs font-bold transition-colors duration-500 ${
              i < current || done ? "bg-emerald-600 text-white" : i === current ? "bg-primary text-primary-foreground" : "bg-muted text-muted-foreground"}`}>
              {i < current || done ? <Icon name="check" bold /> : i + 1}
            </span>
            <span className={`text-[11px] ${i <= current ? "text-foreground" : "text-muted-foreground"}`}>{label}</span>
          </li>
        ))}
      </ol>

      {!done && <Button variant="ghost" size="lg" onClick={onCancel} className="mt-8 text-muted-foreground">Cancel</Button>}
    </div>
  );
}
