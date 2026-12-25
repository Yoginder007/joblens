"use client";

import { useEffect, useRef } from "react";

const TAKES_MS = 1_100;

/** A whole number that counts up to its value. */
export default function AnimatedNumber({ value }: { value: number }) {
  const box = useRef<HTMLSpanElement>(null);
  const shown = useRef(0);

  useEffect(() => {
    const from = shown.current;
    const begin = performance.now();
    const still = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    let frame = 0;
    const count = (now: number) => {
      const part = still ? 1 : Math.min(Math.max(now - begin, 0) / TAKES_MS, 1);
      shown.current = Math.round(value - (value - from) * (1 - part) ** 4); // fast first, then slower
      if (box.current) box.current.textContent = String(shown.current);
      if (part < 1) frame = requestAnimationFrame(count);
    };
    frame = requestAnimationFrame(count);
    return () => cancelAnimationFrame(frame);
  }, [value]);

  return (
    <span className="tabular-nums">
      {/* A screen reader gets the number at once, and only once. */}
      <span className="sr-only">{value}</span>
      <span aria-hidden ref={box}>0</span>
    </span>
  );
}
