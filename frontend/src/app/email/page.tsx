import type { Metadata } from "next";
import EmailLink from "@/components/EmailLink";

export const metadata: Metadata = { title: "Link from an email", robots: { index: false } };

export default function Page() {
  return <EmailLink />;
}
