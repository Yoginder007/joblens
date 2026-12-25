"use client";

import { useEffect, useState } from "react";
import dynamic from "next/dynamic";
import { AnimatePresence, motion, MotionConfig } from "framer-motion";
import AnimatedNumber from "@/components/AnimatedNumber";
import BackendWakingScreen from "@/components/BackendWakingScreen";
import MatchWizard from "@/components/MatchWizard";
import ProcessingState from "@/components/ProcessingState";
import RecentJobsPanel from "@/components/RecentJobsPanel";
import RotatingWord from "@/components/RotatingWord";
import ThemeToggle from "@/components/ThemeToggle";
import UserMenu from "@/components/UserMenu";
import type { AuthMode } from "@/components/AuthModal";
import { Button } from "@/components/ui/button";
import { API_BASE, getFilterOptions, searchJobs } from "@/lib/api";
import { EASE, fadeUp, swap } from "@/lib/motion";
import { signOut } from "@/lib/session";
import { refreshLabel } from "@/lib/ui";
import { useBackendStatus, useLastRefreshed } from "@/lib/useBackendStatus";
import { useMatchFlow } from "@/lib/useMatchFlow";

// Separate downloads, so the first page stays small: the results are needed
// after a match, the log-in box once it is opened.
const ResultsDashboard = dynamic(() => import("@/components/ResultsDashboard"), { ssr: false });
const AuthModal = dynamic(() => import("@/components/AuthModal"), { ssr: false });

type Tab = "match" | "browse";

export default function Home() {
  const [activeTab, setActiveTab] = useState<Tab>("browse");
  const [auth, setAuth] = useState<{ open: boolean; mode: AuthMode } | null>(null);
  const [browseJobCount, setBrowseJobCount] = useState<number | null>(null);
  const [scrolled, setScrolled] = useState(false);

  const openAuth = (mode: AuthMode) => setAuth({ open: true, mode });
  const match = useMatchFlow(activeTab === "match", () => openAuth("login"));

  // Free-tier cold starts: swap the tab content for an animated waking screen
  // until /api/health answers; data fetches retry independently (lib/api.ts).
  const { status: backendStatus, sinceMs: backendSince } = useBackendStatus();
  const refreshed = refreshLabel(useLastRefreshed());
  const backendBlocked = backendStatus === "waking" || backendStatus === "down";

  useEffect(() => {
    searchJobs({ limit: 1, include_facets: false })
      .then((res) => setBrowseJobCount(res.total))
      .catch(() => {});
  }, []);

  // Warm the (cached) filter-option catalogue during idle time so the match
  // wizard's Preferences step and the browse advanced filters open instantly
  // rather than waiting on a fetch the moment the user gets there.
  useEffect(() => {
    const warm = () => void getFilterOptions().catch(() => {});
    if ("requestIdleCallback" in window) {
      const id = window.requestIdleCallback(warm);
      return () => window.cancelIdleCallback(id);
    }
    const t = setTimeout(warm, 1200); // Safari
    return () => clearTimeout(t);
  }, []);

  useEffect(() => {
    const onScroll = () => setScrolled(window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  const handleSignOut = () => {
    signOut();
    match.reset();
  };

  const TABS: { id: Tab; label: string }[] = [
    { id: "browse", label: "Browse All" },
    { id: "match", label: "Match My Résumé" },
  ];

  return (
    <MotionConfig reducedMotion="user">
      <div className="relative min-h-screen text-foreground bg-background font-sans selection:bg-muted selection:text-foreground">

        {/* ── Header ── */}
        <header className={`sticky top-0 z-30 border-b transition-colors duration-150 ${
          scrolled ? "bg-background/80 backdrop-blur-md border-border shadow-sm" : "border-transparent"
        }`}>
          {/* On a phone the tabs have a row of their own. */}
          <div className="max-w-6xl mx-auto px-4 sm:px-6 py-3 flex flex-wrap items-center justify-between gap-x-4 gap-y-2.5">
            <div className="flex items-center gap-3">
              <div className="w-8 h-8 rounded-lg bg-primary flex items-center justify-center">
                <svg className="w-4 h-4 text-primary-foreground" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden>
                  <circle cx="11" cy="11" r="3" strokeWidth={2} />
                  <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M16.5 16.5L21 21" />
                </svg>
              </div>
              <h1 className="text-sm font-semibold tracking-tight">JobLens</h1>
            </div>

            <nav aria-label="Main" className="order-last md:order-none w-full md:w-auto flex items-center gap-1 bg-muted rounded-lg p-1">
              {TABS.map((t) => (
                <button
                  key={t.id}
                  type="button"
                  aria-current={activeTab === t.id ? "page" : undefined}
                  // No reset here: peeking at Browse must not destroy match results.
                  onClick={() => setActiveTab(t.id)}
                  className={`relative flex-1 md:flex-none justify-center px-4 py-1.5 rounded-md text-sm font-medium transition-colors z-10 flex items-center gap-2 whitespace-nowrap ${
                    activeTab === t.id ? "text-foreground" : "text-muted-foreground hover:text-foreground"
                  }`}
                >
                  {activeTab === t.id && (
                    <motion.div
                      layoutId="activeTab"
                      className="absolute inset-0 bg-background rounded-md shadow-sm border border-border"
                      transition={{ type: "spring", stiffness: 380, damping: 30 }}
                    />
                  )}
                  <span className="relative z-10">{t.label}</span>
                  {t.id === "browse" && browseJobCount ? (
                    <span className="relative z-10 px-1.5 py-0.5 rounded-sm text-[10px] font-mono bg-muted-foreground/10 tabular-nums">
                      {browseJobCount}
                    </span>
                  ) : null}
                </button>
              ))}
            </nav>

            <div className="flex items-center gap-2 sm:gap-3">
              <ThemeToggle />
              <UserMenu
                account={match.account}
                onLogin={() => openAuth("login")}
                onSignup={() => openAuth("signup")}
                onSignOut={handleSignOut}
              />
            </div>
          </div>
        </header>

        {auth && (
          <AuthModal open={auth.open} initialMode={auth.mode} onClose={() => setAuth({ ...auth, open: false })} />
        )}

        {/* ── Main ── */}
        <main className="relative z-10 max-w-6xl mx-auto px-4 sm:px-6 py-10 sm:py-12">
          {backendBlocked ? (
            <BackendWakingScreen status={backendStatus} sinceMs={backendSince} />
          ) : (
          <AnimatePresence mode="wait">
            {/* ─── Browse ─── */}
            {activeTab === "browse" && (
              <motion.div key="browse" variants={swap} initial="hidden" animate="show" exit="exit">
                <Hero
                  title={
                    <>
                      <span>Discover </span>
                      <RotatingWord
                        className="text-primary"
                        words={["every open role.", "your next role.", "the perfect fit."]}
                      />
                    </>
                  }
                  subtitle="Browse every open job across all our sources — no résumé required."
                >
                  {!!browseJobCount && (
                    <motion.div
                      initial={{ opacity: 0, y: 8 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ delay: 0.25, duration: 0.5, ease: EASE }}
                      className="mt-6 flex items-center justify-center gap-3 flex-wrap"
                    >
                      <span className="inline-flex items-center gap-2 px-3 py-1.5 rounded-full border border-border bg-background text-sm font-medium">
                        <span className="relative flex h-2 w-2">
                          <span className="motion-safe:animate-ping absolute inline-flex h-full w-full rounded-full bg-green-500 opacity-60" />
                          <span className="relative inline-flex rounded-full h-2 w-2 bg-green-500" />
                        </span>
                        <AnimatedNumber value={browseJobCount} />
                        <span className="text-muted-foreground font-normal">live roles</span>
                      </span>
                      {refreshed && (
                        <span className={`text-sm ${refreshed.stale ? "text-amber-700 dark:text-amber-400" : "text-muted-foreground"}`}>
                          {refreshed.text}
                        </span>
                      )}
                    </motion.div>
                  )}
                </Hero>
                <RecentJobsPanel />
              </motion.div>
            )}

            {/* ─── Match: configure ─── */}
            {activeTab === "match" && match.phase === "configure" && (
              <motion.div key="configure" variants={swap} initial="hidden" animate="show" exit="exit" className="max-w-2xl mx-auto">
                <Hero
                  title="Find your perfect role."
                  subtitle="Upload your résumé and set your preferences. We'll match you with eligible roles and can keep alerting you as new ones land."
                />
                {match.error && <ErrorBanner message={match.error} onClose={match.dismissError} />}
                <motion.div variants={fadeUp} initial="hidden" animate="show">
                  <MatchWizard flow={match} onForget={handleSignOut} />
                </motion.div>
              </motion.div>
            )}

            {/* ─── Match: processing ─── */}
            {activeTab === "match" && match.phase === "processing" && (
              <motion.div key="processing" variants={swap} initial="hidden" animate="show" exit="exit" className="max-w-lg mx-auto">
                <ProcessingState
                  status={match.status}
                  fileName={match.file?.name ?? match.savedResume?.file_name ?? ""}
                  onCancel={() => match.back(2)}
                />
              </motion.div>
            )}

            {/* ─── Match: results ─── */}
            {activeTab === "match" && match.phase === "results" && match.results && (
              <motion.div key="results" variants={swap} initial="hidden" animate="show" exit="exit">
                <div className="flex justify-end gap-2 mb-4">
                  <Button variant="outline" size="lg" onClick={() => match.back(1)}>Change preferences</Button>
                  <Button variant="outline" size="lg" onClick={() => match.back()}>New search</Button>
                </div>
                <ResultsDashboard data={match.results.jobs} filters={match.results.filters} />
              </motion.div>
            )}
          </AnimatePresence>
          )}
        </main>

        {/* ── Footer ── */}
        <footer className="relative z-10 border-t border-border mt-24">
          <div className="max-w-6xl mx-auto px-6 py-8 flex flex-col md:flex-row items-center justify-between gap-4">
            <p className="text-sm text-muted-foreground font-medium">JobLens · Powered by FastAPI + Next.js</p>
            <div className="flex items-center gap-6">
              <a href={`${API_BASE}/api/docs`} target="_blank" rel="noopener noreferrer"
                className="text-sm text-muted-foreground hover:text-foreground transition-colors">API Docs</a>
              <a href={`${API_BASE}/api/health`} target="_blank" rel="noopener noreferrer"
                className="text-sm text-muted-foreground hover:text-foreground transition-colors">Health</a>
            </div>
          </div>
        </footer>
      </div>
    </MotionConfig>
  );
}

function Hero({ title, subtitle, children }: { title: React.ReactNode; subtitle: string; children?: React.ReactNode }) {
  return (
    <motion.div variants={fadeUp} initial="hidden" animate="show" className="text-center mb-12">
      <h2 className="text-4xl md:text-5xl font-semibold tracking-tight mb-4 leading-tight text-foreground">
        {title}
      </h2>
      <p className="text-base text-muted-foreground max-w-lg mx-auto leading-relaxed">{subtitle}</p>
      {children}
    </motion.div>
  );
}

function ErrorBanner({ message, onClose }: { message: string; onClose: () => void }) {
  return (
    <div
      role="alert"
      ref={(banner) => banner?.scrollIntoView({ block: "center" })}
      className="flex items-center gap-3 mb-6 px-4 py-3 rounded-lg bg-destructive/10 border border-destructive/20 text-sm text-destructive"
    >
      <svg className="w-4 h-4 shrink-0" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden>
        <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2}
          d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
      </svg>
      <span className="flex-1 font-medium">{message}</span>
      <button type="button" onClick={onClose} aria-label="Dismiss" className="p-1 hover:opacity-70">
        <svg className="w-4 h-4" fill="none" viewBox="0 0 24 24" stroke="currentColor" aria-hidden>
          <path strokeLinecap="round" strokeLinejoin="round" strokeWidth={2} d="M6 18L18 6M6 6l12 12" />
        </svg>
      </button>
    </div>
  );
}
