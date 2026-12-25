"use client";

import { useMatch } from "@/lib/useMatchFlow";
import Hero from "./Hero";
import { Spinner } from "./Icon";
import MatchWizard from "./MatchWizard";
import Problem from "./Problem";
import ProcessingState from "./ProcessingState";
import Results from "./Results";
import WhenAwake from "./WhenAwake";

/** From a résumé to the jobs that fit it. */
export default function Match() {
  const match = useMatch();
  return (
    <WhenAwake>
      {match.phase === "results" ? <Results match={match} />
        : match.phase === "looking" ? (
          <p role="status" className="flex items-center justify-center gap-3 py-32 text-sm text-muted-foreground">
            <Spinner /> Looking for your résumé…
          </p>
        ) : match.phase === "processing" && match.status ? (
          <div className="mx-auto max-w-lg">
            <ProcessingState status={match.status} fileName={match.file?.name ?? match.resume?.file_name ?? ""}
              onCancel={() => match.back(2)} />
          </div>
        ) : (
          <div className="mx-auto max-w-2xl">
            <Hero title="Find your perfect role."
              subtitle="Upload your résumé and say what you're looking for. We compare it with every open job." />
            {match.error && <Problem message={match.error} onClose={match.dismissError} scrollTo />}
            <MatchWizard match={match} />
          </div>
        )}
    </WhenAwake>
  );
}
