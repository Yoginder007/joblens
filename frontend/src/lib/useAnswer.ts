"use client";

import { useEffect, useState } from "react";

interface Answer<T> {
  /** The answer, or the one before it while a new one is on its way. */
  data?: T;
  /** Set when the last question couldn't be answered. */
  error?: Error;
  loading: boolean;
  /** Loading takes unusually long. */
  slow: boolean;
  retry: () => void;
}

const SLOW_AFTER_MS = 5_000;

/**
 * The answer to a question that can change while we wait, like the jobs for the
 * chosen filters. An answer that arrives after the question has changed is ignored.
 *
 * `ask` has to be the same function every time, not one made while rendering.
 */
export function useAnswer<Q extends string | null, T>(question: Q, ask: (question: NonNullable<Q>) => Promise<T>): Answer<T> {
  const [last, setLast] = useState<{ question?: Q; data?: T; error?: Error }>({});
  const [attempt, setAttempt] = useState(0);
  const [slowOne, setSlowOne] = useState<string | null>(null);
  const loading = question !== null && last.question !== question;

  useEffect(() => {
    if (question === null) return;
    let current = true;
    const patience = setTimeout(() => current && setSlowOne(question), SLOW_AFTER_MS);
    ask(question).then(
      (data) => { if (current) setLast({ question, data }); },
      (error) => { if (current) setLast(({ data }) => ({ question, data, error })); }
    ).finally(() => clearTimeout(patience));
    return () => {
      current = false;
      clearTimeout(patience);
    };
  }, [question, ask, attempt]);

  return {
    data: last.data,
    error: loading ? undefined : last.error,
    loading,
    slow: loading && slowOne === question,
    retry: () => {
      setLast(({ data }) => ({ data }));
      setSlowOne(null);
      setAttempt((n) => n + 1);
    },
  };
}
