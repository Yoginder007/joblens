import type { Metadata } from "next";
import { Geist } from "next/font/google";
import { preconnect } from "react-dom";
import SiteShell from "@/components/SiteShell";
import { ThemeProvider } from "@/components/ThemeProvider";
import { API_BASE } from "@/lib/config";
import "./globals.css";

const geist = Geist({ subsets: ["latin"], variable: "--font-geist" });

const title = "JobLens — See the jobs that match you";
const description =
  "Browse open engineering jobs in India from many career portals, or upload your résumé and see which ones fit your skills and experience.";

export const metadata: Metadata = {
  metadataBase: new URL(`https://${process.env.VERCEL_PROJECT_PRODUCTION_URL ?? "joblens-match.vercel.app"}`),
  title: { default: title, template: "%s · JobLens" },
  description,
  alternates: { canonical: "./" }, // the page without its filters
  openGraph: { title, description, siteName: "JobLens", type: "website", locale: "en_IN", url: "./" },
  twitter: { card: "summary_large_image" },
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  preconnect(API_BASE, { crossOrigin: "anonymous" }); // every page needs it soon
  return (
    // The theme is set by a script before React starts, so the class may differ.
    <html lang="en" suppressHydrationWarning className={geist.variable}>
      <body className="min-h-screen font-sans antialiased">
        <ThemeProvider>
          <SiteShell>{children}</SiteShell>
        </ThemeProvider>
      </body>
    </html>
  );
}
