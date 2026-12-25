"use client";

import { useEffect } from "react";
import { animate, motion, useMotionValue, useReducedMotion, useTransform } from "framer-motion";
import { EASE } from "@/lib/motion";

/** A whole number that counts up to its value. */
export default function AnimatedNumber({ value }: { value: number }) {
  const still = useReducedMotion();
  const shown = useMotionValue(still ? value : 0);
  const text = useTransform(shown, (n) => n.toFixed(0));

  useEffect(() => {
    if (still) return shown.set(value);
    const counting = animate(shown, value, { duration: 1.1, ease: EASE });
    return () => counting.stop();
  }, [value, still, shown]);

  return (
    <span className="tabular-nums">
      {/* A screen reader gets the number at once, and only once. */}
      <span className="sr-only">{value}</span>
      <motion.span aria-hidden>{text}</motion.span>
    </span>
  );
}
