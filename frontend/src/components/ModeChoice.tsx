"use client";

import { changeAddress, useAddress, type MatchMode } from "@/lib/address";
import Segments from "./Segments";

const MODES = [
  { value: "semantic", label: "Smart match" },
  { value: "direct", label: "Skills only" },
] as const satisfies { value: MatchMode; label: string }[];

/** What a score is made of: texts and skills, or only the skills. */
export default function ModeChoice() {
  const { mode } = useAddress();
  return <Segments label="Score by" choices={MODES} chosen={mode} onChoose={(next) => changeAddress({ mode: next })} />;
}
