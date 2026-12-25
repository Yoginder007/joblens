"use client";

import { AnimatePresence, motion } from "framer-motion";
import { changeFilters, clearFilters } from "@/lib/address";
import { pillsOf, type JobFilters } from "@/lib/filters";
import Icon from "./Icon";

/** Every filter that is set, each with a button that takes it away. */
export default function FilterPills({ filters }: { filters: JobFilters }) {
  const pills = pillsOf(filters);
  if (!pills.length) return null;

  return (
    <div className="flex flex-wrap items-center gap-1.5">
      <AnimatePresence initial={false}>
        {pills.map((pill) => (
          <motion.span key={pill.key} layout
            initial={{ opacity: 0, scale: 0.85 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0, scale: 0.85 }}
            transition={{ duration: 0.15 }}
            className="inline-flex max-w-full items-center rounded-full bg-secondary pl-3 text-xs font-medium text-secondary-foreground">
            <span className="truncate">{pill.label}</span>
            <button type="button" onClick={() => changeFilters(pill.without)} aria-label={`Remove filter: ${pill.label}`}
              className="flex size-7 shrink-0 items-center justify-center rounded-full transition-colors hover:bg-foreground/10">
              <Icon name="close" className="size-3" />
            </button>
          </motion.span>
        ))}
      </AnimatePresence>
      <button type="button" onClick={clearFilters}
        className="px-2 py-1.5 text-xs text-muted-foreground underline-offset-2 transition-colors hover:text-foreground hover:underline">
        Clear all
      </button>
    </div>
  );
}
