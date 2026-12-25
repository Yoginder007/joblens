import type { JobSummary } from "@/lib/api";
import Icon from "./Icon";
import { buttonVariants } from "./ui/button";

/** To the posting on the company's own page. Search engines like Adzuna are named. */
export default function ApplyLink({ job, className }: { job: JobSummary; className?: string }) {
  if (!job.job_url) return null;
  return (
    <a href={job.job_url} target="_blank" rel="noopener noreferrer" className={buttonVariants({ className })}>
      Apply
      <span className="sr-only">for {job.title} at {job.company} (opens a new tab)</span>
      <Icon name="open" className="size-3.5" />
    </a>
  );
}
