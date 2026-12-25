import type { Match } from "@/lib/api";
import { dateLabel } from "@/lib/ui";
import ApplyLink from "./ApplyLink";
import CompanyAvatar from "./CompanyAvatar";
import JobFacts from "./JobFacts";
import ScoreRing from "./ScoreRing";
import Skills from "./Skills";

/** The skills a job asks for: those in the résumé, and the others. */
function skillsOf(match: Match): { has: string[]; lacks: string[] } {
  const names = (found: boolean) => match.matched_skills.filter((s) => s.found_in_resume === found).map((s) => s.skill);
  return { has: names(true), lacks: names(false) };
}

/** One job in the list of matches. */
export default function MatchCard({ match, rank, onOpen }: { match: Match; rank: number; onOpen: () => void }) {
  const { has, lacks } = skillsOf(match);
  return (
    <li className="group relative flex flex-col gap-3 rounded-xl border border-border bg-card p-5 shadow-sm transition hover:border-primary/50 hover:shadow-md">
      <span aria-hidden className="absolute -left-2 -top-2 flex h-6 min-w-6 items-center justify-center rounded-md bg-foreground px-1 text-[10px] font-bold text-background shadow-sm">
        {rank}
      </span>
      <div className="flex items-start gap-3">
        <CompanyAvatar name={match.company} className="size-10 text-xs" />
        <div className="min-w-0 flex-1">
          <h2 className="text-sm font-semibold leading-snug text-foreground">
            {/* The button covers the whole card; the link below lies on top of it. */}
            <button type="button" onClick={onOpen}
              className="text-left outline-none after:absolute after:inset-0 after:rounded-xl focus-visible:after:ring-3 focus-visible:after:ring-ring/50">
              {match.title}
            </button>
          </h2>
          <p className="mt-0.5 text-xs text-muted-foreground">
            <span className="font-medium text-foreground">{match.company}</span>
            {match.source !== match.company && ` · via ${match.source}`}
          </p>
        </div>
        <ScoreRing value={match.match_score} />
      </div>
      <JobFacts job={match} />
      <p className="line-clamp-2 text-xs leading-relaxed text-muted-foreground">{match.summary}</p>
      {has.length + lacks.length > 0 ? (
        <div className="space-y-1.5">
          <Skills names={has} found most={5} />
          <Skills names={lacks} found={false} most={3} />
        </div>
      ) : (
        <p className="text-xs text-muted-foreground">The posting names no skills that we know.</p>
      )}
      <div className="mt-auto flex items-center justify-between gap-3 border-t border-border pt-3">
        <p className="text-xs text-muted-foreground">{dateLabel(match)}</p>
        <span aria-hidden className="ml-auto text-xs font-medium text-muted-foreground group-hover:underline">Details</span>
        <ApplyLink job={match} className="relative" />
      </div>
    </li>
  );
}

/** Where a score comes from, shown with the details of a job. */
export function WhyItFits({ match }: { match: Match }) {
  const { has, lacks } = skillsOf(match);
  const parts = [
    ["Your text and the posting", match.semantic_similarity === null ? "not compared yet" : `${Math.round(match.semantic_similarity)}% alike`],
    ["Skills", has.length + lacks.length ? `${has.length} of ${has.length + lacks.length}` : "none named"],
  ];
  return (
    <section aria-label="Why it fits" className="mb-6 space-y-3 rounded-lg border border-border bg-muted/40 p-4">
      <div className="flex items-center gap-4">
        <ScoreRing value={match.match_score} />
        <p className="text-sm leading-relaxed text-foreground">{match.reasoning}</p>
      </div>
      <dl className="space-y-1 text-xs">
        {parts.map(([name, value]) => (
          <div key={name} className="flex justify-between gap-4">
            <dt className="text-muted-foreground">{name}</dt>
            <dd className="font-medium text-foreground">{value}</dd>
          </div>
        ))}
      </dl>
      <Skills names={has} found />
      <Skills names={lacks} found={false} />
      {lacks.length > 0 && (
        <p className="text-xs text-muted-foreground">Do you know one of the missing skills? Name it in your résumé, and your score goes up.</p>
      )}
    </section>
  );
}
