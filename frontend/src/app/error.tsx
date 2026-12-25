"use client";

import { useEffect } from "react";
import Hero from "@/components/Hero";
import { Button } from "@/components/ui/button";

/** Shown in place of a page that broke. */
export default function ErrorPage({ error, retry }: { error: unknown; retry: () => void }) {
  useEffect(() => console.error(error), [error]);
  return (
    <div role="alert" className="py-10 text-center">
      <Hero title="Something went wrong" subtitle="This page ran into a problem. Your résumé and your alerts are safe." />
      <Button size="lg" onClick={() => retry()}>Try again</Button>
    </div>
  );
}
