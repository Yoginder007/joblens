"use client";

import { useEffect, useRef, useState } from "react";
import {
  ApiError,
  getEligibleJobs,
  listResumes,
  startGuestVisit,
  uploadResume,
  waitForResume,
  type EligibleJobsResponse,
  type Resume,
  type SearchFilters,
} from "@/lib/api";
import { getSession, saveLogin, setSession, useSession } from "@/lib/session";

/** Where the person is: filling in the form, waiting, or looking at the jobs. */
export type MatchPhase = "configure" | "processing" | "results";
export type MatchStatus = "uploading" | Resume["status"];

const loginEnded = (e: unknown) => e instanceof ApiError && e.status === 401;

/**
 * From a résumé to the jobs that fit: everything the "Match" page remembers and does.
 *
 * `active` says whether that page is open, `askForLogin` opens the log-in box.
 */
export function useMatchFlow(active: boolean, askForLogin: () => void) {
  const session = useSession();
  const [phase, setPhase] = useState<MatchPhase>("configure");
  const [step, setStep] = useState(0); // of the form
  const [status, setStatus] = useState<MatchStatus>("uploading");
  const [error, setError] = useState<string | null>(null);
  const [results, setResults] = useState<{ jobs: EligibleJobsResponse; filters: SearchFilters } | null>(null);

  // What a guest types; until then their last visit fills it in.
  const [typedName, setFullName] = useState<string | null>(null);
  const [typedEmail, setEmail] = useState<string | null>(null);
  const fullName = typedName ?? session?.fullName ?? "";
  const email = typedEmail ?? session?.email ?? "";

  // The current login counts for an account, and for a guest with the same email.
  const login = session?.account || session?.email === email.trim().toLowerCase() ? session : null;

  const [file, setFile] = useState<File | null>(null);
  // A résumé the server has read before can be matched again without the file.
  const [saved, setSaved] = useState<{ owner: string; resume: Resume | null } | null>(null);
  const savedResume = saved && saved.owner === login?.candidateId ? saved.resume : null;

  const filters = useRef<SearchFilters>({});
  const running = useRef<AbortController | null>(null);

  // Look for that résumé when the form is opened, once per person.
  const unknown = active && phase === "configure" && saved?.owner !== session?.candidateId;
  useEffect(() => {
    if (!unknown || !session) return;
    let current = true;
    listResumes(session.token).then(
      (resumes) => {
        const last = resumes.find((r) => r.status !== "failed") ?? null;
        if (current) setSaved({ owner: session.candidateId, resume: last });
      },
      () => {} // then the person chooses a file
    );
    return () => { current = false; };
  }, [unknown, session]);

  const run = async () => {
    const { signal } = (running.current = new AbortController());
    const used = filters.current;
    let who = login;
    const guestVisit = async () => (who = saveLogin(await startGuestVisit(email, fullName), false));

    setError(null);
    setStatus("uploading");
    setPhase("processing");
    try {
      who ??= await guestVisit();
      let resume = savedResume;
      if (file) {
        resume = await uploadResume(who.token, file, signal).catch(async (e) => {
          // A guest visit that has ended starts again by itself. An account has to log in.
          if (who?.account || !loginEnded(e)) throw e;
          return uploadResume((await guestVisit()).token, file, signal);
        });
      }
      if (!resume) return setPhase("configure"); // the button is off without one

      if (resume.status !== "ready") resume = await waitForResume(who.token, resume.id, setStatus, signal);
      setStatus("ready");
      // Searching again with other preferences needs no second upload.
      setSaved({ owner: who.candidateId, resume });
      setFile(null);

      const [jobs] = await Promise.all([
        getEligibleJobs(who.token, resume.id, used, signal),
        new Promise((done) => setTimeout(done, 450)), // time to see "Ready!"
      ]);
      if (signal.aborted) return;
      setResults({ jobs, filters: used });
      setPhase("results");
    } catch (e) {
      if (signal.aborted) return;
      let message = e instanceof Error ? e.message : "Something went wrong";
      if (loginEnded(e)) {
        if (getSession()?.token === who?.token) setSession(null);
        if (who?.account) askForLogin();
        else {
          message = "Your last visit has ended. Please upload your résumé again.";
          setStep(0);
        }
      }
      setError(message);
      setPhase("configure");
    }
  };

  /** Back to the form, with everything still filled in. */
  const back = (toStep = 0) => {
    running.current?.abort();
    setError(null);
    setStep(toStep);
    setPhase("configure");
  };

  /** Forget this person, for example when they sign out. */
  const reset = () => {
    back();
    setResults(null);
    setFile(null);
    setSaved(null);
    setFullName(null);
    setEmail(null);
  };

  return {
    account: session?.account ? session : null,
    knownGuest: !!login && !login.account,
    phase, step, setStep, status, error, results,
    fullName, setFullName, email, setEmail,
    file, setFile, savedResume,
    setFilters: (next: SearchFilters) => { filters.current = next; },
    run, back, reset,
    dismissError: () => setError(null),
  };
}

export type MatchFlow = ReturnType<typeof useMatchFlow>;
