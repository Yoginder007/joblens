import type { Metadata } from "next";
import Link from "next/link";
import Hero from "@/components/Hero";
import { buttonVariants } from "@/components/ui/button";

export const metadata: Metadata = { title: "Page not found" };

export default function NotFound() {
  return (
    <div className="py-10 text-center">
      <Hero title="This page doesn't exist" subtitle="The address may be mistyped, or the page has moved." />
      <Link href="/" className={buttonVariants({ size: "lg" })}>See all open jobs</Link>
    </div>
  );
}
