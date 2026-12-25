import type { JobSummary } from "@/lib/api";
import { JOB_TYPES, WORK_MODELS, labelOf } from "@/lib/filters";
import { dateLabel, payLabel, yearsLabel } from "@/lib/ui";
import Icon, { type IconName } from "./Icon";

/** The facts of a job as small labels. `all` also names what the posting doesn't say. */
export default function JobFacts({ job, all }: { job: JobSummary; all?: boolean }) {
  const pay = payLabel(job);
  const years = job.required_experience_years;
  return (
    <ul className="flex flex-wrap items-center gap-1.5">
      {job.location && <Fact icon="pin">{job.location}</Fact>}
      {years !== null ? <Fact icon="clock">{yearsLabel(years)}</Fact> : all && <Fact icon="clock">Experience not stated</Fact>}
      {job.work_model ? <Fact>{labelOf(WORK_MODELS, job.work_model)}</Fact> : all && <Fact>Work model not stated</Fact>}
      {job.job_type && (all || job.job_type !== "full-time") && <Fact>{labelOf(JOB_TYPES, job.job_type)}</Fact>}
      {pay && <Fact>{pay}</Fact>}
      {all && <Fact>{dateLabel(job)}</Fact>}
    </ul>
  );
}

function Fact({ icon, children }: { icon?: IconName; children: React.ReactNode }) {
  return (
    <li className="inline-flex max-w-full items-center gap-1 rounded-sm bg-muted px-2 py-0.5 text-xs font-medium text-muted-foreground">
      {icon && <Icon name={icon} className="size-3" />}
      <span className="truncate">{children}</span>
    </li>
  );
}
