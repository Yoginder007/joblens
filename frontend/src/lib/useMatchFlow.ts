"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState } from "react";
import { useAddress } from "./address";
import {
  ApiError, correctYears, deletePerson, getMatches, listResumes, startGuestVisit, uploadResume, waitForResume, type Resume,
} from "./api";
import { toParams } from "./filters";
import { getSession, saveLogin, setSession, signOut, useSession, type Session } from "./session";
import { useAnswer } from "./useAnswer";

export type MatchStatus = "uploading" | Resume["status"];
/** The boxes that can open over a page. */
export type DialogName = "login" | "signup" | "alerts" | "delete";

const FIRST = 50; // matches to start with
export const MOST = 200; // the server gives no more at once

const loginEnded = (e: unknown) => e instanceof ApiError && e.status === 401;

/**
 * From a résumé to the jobs that fit: what the "Match" page remembers and does.
 * It lives outside of that page, so nothing is lost on a visit to "Browse".
 *
 * `active` says whether the page is open.
 */
export function useMatchFlow(active: boolean, openDialog: (name: DialogName) => void) {
  const session = useSession();
  const { filters, mode } = useAddress();
  const [step, setStep] = useState(0); // of the form
  const [editing, setEditing] = useState(false); // the form, although there is a résumé
  const [status, setStatus] = useState<MatchStatus | null>(null); // set while a résumé is being read
  const [error, setError] = useState<string | null>(null);
  const running = useRef<AbortController | null>(null);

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
  const resume = saved && saved.owner === login?.candidateId ? saved.resume : null;
  const looking = !!session && saved?.owner !== session.candidateId;

  const phase = status ? "processing"
    : editing ? "configure"
    : looking ? "looking"
    : resume?.status === "ready" ? "results"
    : "configure";

  /** The server doesn't know this login any more. */
  const endLogin = useCallback((who: Session) => {
    if (getSession()?.token === who.token) setSession(null);
    if (who.account) openDialog("login");
  }, [openDialog]);

  // Look for that résumé when the page is opened, once per person.
  useEffect(() => {
    if (!active || !looking || !session) return;
    let current = true;
    const found = (last: Resume | null) => current && setSaved({ owner: session.candidateId, resume: last });
    listResumes(session.token).then(
      (resumes) => found(resumes.find((r) => r.status !== "failed") ?? null),
      (e) => {
        if (current && loginEnded(e)) endLogin(session);
        else found(null); // then the person chooses a file
      }
    );
    return () => { current = false; };
  }, [active, looking, session, endLogin]);

  // ── The jobs ──

  const [more, setMore] = useState({ list: "", limit: FIRST });
  let list: string | null = null; // which jobs we ask for
  if (active && phase === "results" && resume) {
    const params = toParams(filters);
    params.set("resume_id", resume.id);
    params.set("match_mode", mode);
    list = params.toString();
  }
  const limit = more.list === list ? more.limit : FIRST;
  const ask = useCallback(
    (question: string) => getMatches(login?.token ?? "", question).catch((e) => {
      if (login && loginEnded(e)) endLogin(login);
      throw e;
    }),
    [login, endLogin]
  );
  const answer = useAnswer(list && `${list}&limit=${limit}`, ask);

  // ── What the person can do ──

  const run = async () => {
    const { signal } = (running.current = new AbortController());
    let who = login;
    const guestVisit = async () => (who = saveLogin(await startGuestVisit(email, fullName), false));

    setError(null);
    try {
      let next = resume;
      if (file || next?.status !== "ready") {
        setStatus(file ? "uploading" : "processing");
        who ??= await guestVisit();
        if (file) {
          next = await uploadResume(who.token, file, signal).catch(async (e) => {
            // A guest visit that has ended starts again by itself. An account has to log in.
            if (who?.account || !loginEnded(e)) throw e;
            return uploadResume((await guestVisit()).token, file, signal);
          });
        }
        if (!next) throw new Error("Please choose your résumé first.");
        next = await waitForResume(who.token, next.id, setStatus, signal);
        // Searching again needs no second upload.
        setSaved({ owner: who.candidateId, resume: next });
        setFile(null);
        await new Promise((done) => setTimeout(done, 450)); // time to see "Ready!"
        if (signal.aborted) return;
      }
      setStatus(null);
      setEditing(false);
    } catch (e) {
      if (signal.aborted) return;
      setStatus(null);
      setEditing(true);
      let message = e instanceof Error ? e.message : "Something went wrong";
      if (who && loginEnded(e)) {
        endLogin(who);
        if (!who.account) {
          message = "Your last visit has ended. Please upload your résumé again.";
          setStep(0);
        }
      }
      setError(message);
    }
  };

  /** Back to the form, with everything still filled in. */
  const back = (toStep = 0) => {
    running.current?.abort();
    setStatus(null);
    setError(null);
    setStep(toStep);
    setEditing(true);
  };

  /** Sign out, or "that's not me". */
  const forget = () => {
    signOut();
    back();
    setEditing(false);
    setFile(null);
    setSaved(null);
    setFullName(null);
    setEmail(null);
  };

  /** Delete the account or guest visit, and everything the server knows about the person. */
  const erase = async () => {
    if (!session) return;
    await deletePerson(session.token);
    setSession(null); // there is nothing left to sign out of
    forget();
  };

  /** The years of experience, as the person says them. null: "I'd rather not say". */
  const setYears = async (years: number | null) => {
    if (!login || !resume) return;
    const corrected = await correctYears(login.token, resume.id, years);
    setSaved({ owner: login.candidateId, resume: corrected });
    answer.retry();
  };

  return {
    account: session?.account ? session : null,
    knownGuest: !!login && !login.account,
    login, phase, step, setStep, status, error, resume, file, setFile,
    fullName, setFullName, email, setEmail,
    /** Those of another person or résumé are never shown while new ones are loading. */
    matches: answer.data?.resume_id === resume?.id ? answer.data : undefined,
    loading: answer.loading, slow: answer.slow, problem: answer.error, retry: answer.retry,
    limit, showMore: () => list && setMore({ list, limit: Math.min(limit * 2, MOST) }),
    run, back, forget, erase, setYears, openDialog,
    showMatches: () => { setEditing(false); setFile(null); },
    dismissError: () => setError(null),
  };
}

export type MatchFlow = ReturnType<typeof useMatchFlow>;

/** Filled by SiteShell. */
export const MatchContext = createContext<MatchFlow | null>(null);

export function useMatch(): MatchFlow {
  const match = useContext(MatchContext);
  if (!match) throw new Error("useMatch only works inside of SiteShell");
  return match;
}
