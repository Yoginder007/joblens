"use client";

import type { ReactNode } from "react";
import { getJob, type JobSummary } from "@/lib/api";
import { useAnswer } from "@/lib/useAnswer";
import CompanyAvatar from "./CompanyAvatar";
import { LABEL } from "./Choices";
import Icon from "./Icon";
import JobFacts from "./JobFacts";
import Problem from "./Problem";
import Skills from "./Skills";
import { buttonVariants } from "./ui/button";

export interface JobDetailsProps {
  id: string;
  /** What the list already knows, shown while the full text is loading. */
  known?: JobSummary;
  /** For the title, when the details are a dialog. It has a close button beside it. */
  titleId?: string;
  /** Shown before the skills and the description. */
  children?: ReactNode;
}

/** Everything about one job. */
export default function JobDetails({ id, known, titleId, children }: JobDetailsProps) {
  const { data, error, loading, retry } = useAnswer(id, getJob);
  const text = data?.id === id ? data.description : undefined;
  const job = data?.id === id ? data : known;

  if (!job) {
    return (
      <div className="p-6">
        {error ? <Problem message={error.message} onRetry={retry} /> : <TextSkeleton />}
      </div>
    );
  }
  return (
    <article className="p-6">
      <div className={`mb-4 flex items-start gap-3 ${titleId ? "pr-12" : ""}`}>
        <CompanyAvatar key={job.company} name={job.company} className="size-11 text-sm" />
        <div className="min-w-0">
          <h2 id={titleId} className="text-lg font-bold leading-snug text-foreground">{job.title}</h2>
          <p className="mt-1 text-sm text-muted-foreground">
            <span className="font-medium text-foreground">{job.company}</span>
            {job.source !== job.company && ` · via ${job.source}`}
            {job.role_category && ` · ${job.role_category}`}
          </p>
        </div>
      </div>

      <div className="mb-5"><JobFacts job={job} all /></div>

      {!job.is_active ? (
        <p role="status" className="mb-6 rounded-lg bg-muted px-4 py-3 text-sm text-foreground">
          This job is closed. The company doesn&apos;t list it any more.
        </p>
      ) : job.job_url && (
        <a href={job.job_url} target="_blank" rel="noopener noreferrer"
          className={buttonVariants({ size: "lg", className: "mb-6 h-11 w-full font-semibold" })}>
          Apply on {job.source}
          <Icon name="open" />
          <span className="sr-only">(opens a new tab)</span>
        </a>
      )}

      {children || (job.technical_skills.length > 0 && (
        <div className="mb-6">
          <h3 className={`${LABEL} mb-2`}>Skills</h3>
          <Skills names={job.technical_skills} />
        </div>
      ))}

      <h3 className={`${LABEL} mb-2`}>Description</h3>
      {text !== undefined ? (
        <p className="whitespace-pre-line break-words text-sm leading-relaxed text-foreground">{text || "The posting has no text."}</p>
      ) : error ? <Problem message={error.message} onRetry={retry} /> : loading && <TextSkeleton />}
    </article>
  );
}

function TextSkeleton() {
  return (
    <div role="status" aria-label="Loading" className="space-y-3">
      {["w-full", "w-11/12", "w-4/5", "w-full", "w-2/3"].map((width, i) => (
        <div key={i} className={`h-3 animate-pulse rounded bg-muted ${width}`} />
      ))}
    </div>
  );
}
