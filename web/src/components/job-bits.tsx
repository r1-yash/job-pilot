import type { ComponentProps } from "react"
import { cn } from "cn"
import { ActButton } from "@/components/bits"
import { APPLIED, queued } from "@/lib/jobs"
import { useData } from "@/lib/store"
import type { Job } from "@/lib/types"

/** Queue one job. Says so when it is queued already, and is gone once there is an application. */
export function ApplyButton({ job, ...props }: { job: Job } & Partial<ComponentProps<typeof ActButton>>) {
  const busy = useData((s) => queued(s.queue.entries, job.job_id))
  if (APPLIED.includes(job.status)) return null
  if (busy) return <span className="text-sm text-muted-foreground sm:whitespace-nowrap">In the queue</span>
  return <ActButton aria-label={`Apply to ${job.title} at ${job.company}`} path="apply" body={{ job_id: job.job_id }} {...props}>Apply</ActButton>
}

/** A match score, 0 to 100, as a number over a small gauge. */
export function Fit({ job, className }: { job: Job; className?: string }) {
  if (job.fit_score === "") return null
  return (
    <span role="img" aria-label={`Fit ${job.fit_score} of 100`} className={cn("inline-grid w-9 shrink-0 gap-1 text-center text-[0.9375rem] leading-none font-bold", className)}>
      {job.fit_score}
      <span className="block h-[3px] bg-border"><span className="block h-full bg-signal" style={{ width: `${Math.min(100, Math.max(0, +job.fit_score || 0))}%` }} /></span>
    </span>
  )
}
