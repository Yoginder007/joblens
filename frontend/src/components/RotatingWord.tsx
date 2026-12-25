"use client";

import { useEffect, useState } from "react";
import { useMediaQuery } from "@/lib/useMediaQuery";

/** Shows one text after the other in the same place. Whoever prefers less movement, or
 * listens to the page, gets only the first one. */
export default function RotatingWord({ words, everyMs = 2_600 }: { words: string[]; everyMs?: number }) {
  const [index, setIndex] = useState(0);
  const still = useMediaQuery("(prefers-reduced-motion: reduce)");

  useEffect(() => {
    if (still) return;
    const timer = setInterval(() => setIndex((i) => (i + 1) % words.length), everyMs);
    return () => clearInterval(timer);
  }, [still, words.length, everyMs]);

  return (
    <>
      <span className="sr-only">{words[0]}</span>
      {/* All of them lie in one cell, so the headline keeps its width. */}
      <span aria-hidden className="inline-grid justify-items-start overflow-hidden align-bottom">
        {words.map((word, i) => (
          <span key={word} className={`col-start-1 row-start-1 whitespace-nowrap transition-[translate,opacity] duration-550 ease-enter ${
            i === index ? "" : i < index ? "-translate-y-[105%] opacity-0" : "translate-y-[105%] opacity-0"}`}>
            {word}
          </span>
        ))}
      </span>
    </>
  );
}
