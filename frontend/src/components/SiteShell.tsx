"use client";

import { useCallback, useEffect, useState, type ReactNode } from "react";
import dynamic from "next/dynamic";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { motion, MotionConfig } from "framer-motion";
import { changeAddress, filtersInAddress } from "@/lib/address";
import { API_BASE, useServer } from "@/lib/server";
import { MatchContext, useMatchFlow, type DialogName } from "@/lib/useMatchFlow";
import Logo from "./Logo";
import ThemeToggle from "./ThemeToggle";
import UserMenu from "./UserMenu";

// Downloaded when somebody opens them, so the first page stays small.
const AuthModal = dynamic(() => import("./AuthModal"), { ssr: false });
const DeleteData = dynamic(() => import("./DeleteData"), { ssr: false });
const MyAlerts = dynamic(() => import("./MyAlerts"), { ssr: false });

const TABS = [
  { href: "/", label: "Browse All" },
  { href: "/match", label: "Match My Résumé" },
];

/** What all pages share: header, footer, log-in box, and the matches found so far. */
export default function SiteShell({ children }: { children: ReactNode }) {
  const path = usePathname();
  const router = useRouter();
  const { health } = useServer();
  const [dialog, setDialog] = useState<{ name: DialogName; open: boolean } | null>(null);
  const openDialog = useCallback((name: DialogName) => setDialog({ name, open: true }), []);
  // It keeps its name while it fades out.
  const closeDialog = useCallback(() => setDialog((last) => last && { ...last, open: false }), []);
  const box = { open: !!dialog?.open, onClose: closeDialog };
  const match = useMatchFlow(path === "/match", openDialog);

  // After "Back", or a link from an email in the same tab, there is another page below the box.
  useEffect(() => {
    window.addEventListener("popstate", closeDialog);
    return () => window.removeEventListener("popstate", closeDialog);
  }, [closeDialog]);

  return (
    <MotionConfig reducedMotion="user">
      <MatchContext value={match}>
        <a href="#content" className="sr-only z-50 rounded-lg bg-primary text-sm font-semibold text-primary-foreground focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:px-4 focus:py-2">
          Skip to the content
        </a>

        <Header>
          {/* On a phone the tabs have a row of their own. */}
          <nav aria-label="Main" className="order-last flex w-full items-center gap-1 rounded-lg bg-muted p-1 md:order-0 md:w-auto">
            {TABS.map(({ href, label }) => (
              <Link key={href} href={href} aria-current={path === href ? "page" : undefined}
                onNavigate={(event) => {
                  event.preventDefault(); // the filters come along
                  router.push(href + filtersInAddress());
                }}
                className={`relative z-10 flex flex-1 items-center justify-center gap-2 whitespace-nowrap rounded-md px-3 py-1.5 text-sm font-medium transition-colors sm:px-4 md:flex-none ${
                  path === href ? "text-foreground" : "text-muted-foreground hover:text-foreground"
                }`}>
                {path === href && (
                  <motion.span layoutId="activeTab" transition={{ type: "spring", stiffness: 380, damping: 30 }}
                    className="absolute inset-0 -z-10 rounded-md border border-border bg-background shadow-sm" />
                )}
                {label}
                {href === "/" && !!health?.active_jobs && (
                  <span className="rounded-sm bg-muted-foreground/10 px-1.5 py-0.5 font-mono text-[10px] tabular-nums">
                    {health.active_jobs}<span className="sr-only"> jobs</span>
                  </span>
                )}
              </Link>
            ))}
          </nav>

          <div className="flex items-center gap-2 sm:gap-3">
            <ThemeToggle />
            <UserMenu account={match.account}
              onLogin={() => openDialog("login")}
              onSignup={() => openDialog("signup")}
              onAlerts={health?.email_alerts ? () => openDialog("alerts") : undefined}
              onSignOut={match.forget}
              onDelete={() => openDialog("delete")} />
          </div>
        </Header>

        {(dialog?.name === "login" || dialog?.name === "signup") && <AuthModal {...box} initialMode={dialog.name} />}
        {dialog?.name === "alerts" && <MyAlerts {...box} />}
        {dialog?.name === "delete" && <DeleteData {...box} />}

        <main id="content" tabIndex={-1} className="mx-auto max-w-6xl px-4 py-10 outline-none sm:px-6 sm:py-12">
          {children}
        </main>

        <footer className="mt-24 border-t border-border">
          <div className="mx-auto flex max-w-6xl flex-col items-center justify-between gap-4 px-6 py-8 text-sm text-muted-foreground md:flex-row">
            <p className="font-medium">JobLens · Powered by FastAPI + Next.js</p>
            <div className="flex items-center gap-6">
              {[["API Docs", "/api/docs"], ["Health", "/api/health"]].map(([label, address]) => (
                <a key={address} href={API_BASE + address} target="_blank" rel="noopener noreferrer"
                  className="py-1 transition-colors hover:text-foreground">{label}</a>
              ))}
            </div>
          </div>
        </footer>
      </MatchContext>
    </MotionConfig>
  );
}

/** Stays at the top, and gets a background once the page scrolls under it. */
function Header({ children }: { children: ReactNode }) {
  const path = usePathname();
  const [scrolled, setScrolled] = useState(false);
  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  return (
    <header className={`sticky top-0 z-30 border-b transition-colors duration-150 ${
      scrolled ? "border-border bg-background/80 shadow-sm backdrop-blur-md" : "border-transparent"
    }`}>
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-4 gap-y-2.5 px-4 py-3 sm:px-6">
        <Link href="/" className="flex items-center gap-3 rounded-lg text-sm font-semibold tracking-tight"
          onNavigate={(event) => {
            if (path !== "/") return;
            event.preventDefault(); // we are there already, so only start afresh
            changeAddress({ filters: {}, sort: "date", page: 1, job: undefined });
            window.scrollTo({ top: 0 });
          }}>
          <Logo className="size-8" />
          {/* On the smallest phones only the picture, or the header needs a third row. */}
          <span className="max-[359px]:sr-only">JobLens</span>
        </Link>
        {children}
      </div>
    </header>
  );
}
