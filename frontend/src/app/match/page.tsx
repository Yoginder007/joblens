import type { Metadata } from "next";
import Match from "@/components/Match";

export const metadata: Metadata = { title: "Match my résumé" };

export default function Page() {
  return <Match />;
}
