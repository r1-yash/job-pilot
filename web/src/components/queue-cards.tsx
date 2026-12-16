import type { ReactNode } from "react"
import { cn } from "cn"
import { motion } from "motion/react"
import { ActButton, Face, More, WebLink } from "@/components/bits"
import { JobRoute } from "@/components/flight-path"
import { AnswerForm, ReplyForm } from "@/components/forms"
import { Said } from "@/components/said"
import { Button } from "@/components/ui/button"
import { clock } from "@/lib/format"
import { ease } from "@/lib/motion"
import { choices, names, says, TASK } from "@/lib/queue"
import { openJob, useData } from "@/lib/store"
import type { Entry } from "@/lib/types"

/** A list item that comes and goes smoothly. Use inside AnimatePresence, keyed by the entry's ID. */
export function Item({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <motion.li
      layout="position"
      initial={{ opacity: 0, y: 6 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, transition: { duration: 0.12 } }}
      transition={{ duration: 0.2, ease }}
      className={className}
    >
      {children}
    </motion.li>
  )
}

function Who({ e }: { e: Entry }) {
  const [title, sub] = names(e)
  return (
    <div className="flex items-start gap-3">
      <Face name={e.kind === "job" ? sub : undefined} />
      <div className="min-w-0 flex-1">
        <h3 className="leading-snug font-semibold">{e.kind === "job" ? <WebLink url={e.url}>{title}</WebLink> : title}</h3>
        {sub && <p className="text-sm [overflow-wrap:anywhere] text-muted-foreground">{sub}</p>}
      </div>
    </div>
  )
}

const Message = ({ children }: { children: ReactNode }) => <p className="mt-3 whitespace-pre-line [overflow-wrap:anywhere]">{children}</p>

export function Log({ e }: { e: Entry }) {
  if (e.log.length < 2) return null
  return (
    <More label="What happened">
      <ul className="max-h-60 overflow-y-auto text-sm">
        {e.log.map((l, i) => (
          <li key={i} className="grid grid-cols-[3.2rem_1fr] gap-2 py-1 [overflow-wrap:anywhere]">
            <time className="text-muted-foreground">{clock(l.at)}</time>
            <span>{l.text}</span>
          </li>
        ))}
      </ul>
    </More>
  )
}

function Remove({ e, text = "Remove" }: { e: Entry; text?: string }) {
  return <ActButton variant="ghost" path="remove" body={{ id: e.id }} aria-label={`${text}: ${names(e)[0]}`}>{text}</ActButton>
}

function Questions({ e }: { e: Entry }) {
  const known = useData((s) => s.questions)
  return Object.entries(e.questions).map(([k, text]) => <AnswerForm key={k} name={k} label={text} kind={known.find((q) => q.key === k)?.kind} entry={e.id} />)
}

/** Something waits for the user: a question, a filled form, or a session that closed. */
export function NeedsCard({ e }: { e: Entry }) {
  const first = says(e)
  const asks = Object.keys(e.questions).length > 0
  return (
    <div className="h-full rounded-xl border border-input bg-card p-5 shadow-soft">
      <Who e={e} />
      {first && <Message>{first}</Message>}
      {e.message && <Message>{e.message}</Message>}
      <Questions e={e} />
      {e.choices.length > 0 && (
        <div className="mt-4 flex flex-wrap gap-2">
          {e.choices.map((c) => <ActButton key={c} path="reply" body={{ id: e.id, text: c }}>{c}</ActButton>)}
        </div>
      )}
      {e.actions.includes("reply") && !asks && <ReplyForm id={e.id} />}
      <div className="mt-4 flex flex-wrap items-center gap-2 empty:hidden">
        {choices(e).map((a, i) => <ActButton key={a.text} variant={i ? "outline" : "default"} path={a.path} body={a.body}>{a.text}</ActButton>)}
        {e.job_id && <Button type="button" variant="outline" onClick={() => openJob(e.job_id)}>Details</Button>}
        {e.actions.includes("remove") && <Remove e={e} />}
      </div>
      <Log e={e} />
    </div>
  )
}

/** Claude's question during setup, on the first visit. */
export function SetupCard({ e }: { e: Entry }) {
  const draft = useData((s) => s.setup.draft)
  const first = says(e)
  const asks = Object.keys(e.questions).length > 0
  const main = choices(e)
  return (
    <div className="rounded-xl border bg-card p-5 shadow-soft sm:p-6">
      {first && <p className="mb-3">{first}</p>}
      {e.message && <Said key={e.message} text={e.message} />}
      {draft && <ActButton className="mt-4" path="draft" body={{}}>Open the draft resume</ActButton>}
      <Questions e={e} />
      {(e.choices.length > 0 || main.length > 0) && (
        <div className="mt-5 flex flex-wrap gap-2">
          {e.choices.map((c, i) => <ActButton key={c} size="lg" variant={i ? "outline" : "default"} path="reply" body={{ id: e.id, text: c }}>{c}</ActButton>)}
          {main.map((a, i) => <ActButton key={a.text} size="lg" variant={i || e.choices.length ? "outline" : "default"} path={a.path} body={a.body}>{a.text}</ActButton>)}
        </div>
      )}
      {e.actions.includes("reply") && !asks && <ReplyForm id={e.id} label="What should change?" />}
      <div className="mt-5 flex flex-wrap items-start justify-between gap-x-4 border-t pt-3">
        <div className="min-w-0 flex-1"><Log e={e} /></div>
        {e.actions.includes("remove") && <Remove e={e} text="Start over" />}
      </div>
    </div>
  )
}

const REACHED: Record<string, number> = { found: 1, triaged: 2, skipped: 2, prepared: 3, filled: 4, submitted: 5 }

/** Claude is on it now. */
export function WorkingCard({ e }: { e: Entry }) {
  const permission = useData((s) => s.permission)
  const status = useData((s) => s.jobs.find((j) => j.job_id === e.job_id)?.status)
  const at = e.state === "submitting" ? 4 : Math.min(4, REACHED[status ?? ""] ?? 0)
  const text = permission ? "Needs permission: answer in the terminal." : e.message || TASK[e.kind]?.[1] || "Starting"
  return (
    <div className="rounded-xl border bg-card p-5 shadow-soft">
      {e.kind !== "setup" && <Who e={e} />}
      {e.kind === "job" && <JobRoute at={at} />}
      <div className={cn("flex items-start gap-3", e.kind !== "setup" && "mt-4")}>
        <span className="mt-[7px] size-2 shrink-0 rounded-full bg-foreground" aria-hidden="true" />
        <motion.p key={text} initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} className="min-w-0 whitespace-pre-line [overflow-wrap:anywhere]">{text}</motion.p>
      </div>
      <Log e={e} />
    </div>
  )
}

/** One line for what waits or is over. */
export function Line({ e }: { e: Entry }) {
  const [title, sub] = names(e)
  const said = ["failed", "done", "parked"].includes(e.state) ? e.message : ""
  const text = [e.kind === "job" && sub, said].filter(Boolean).join(": ") || (e.state === "failed" ? "Could not be done" : e.kind === "setup" && e.state === "queued" ? "Waiting for Claude to start" : "")
  const heading = <h3 className="truncate font-semibold">{title}</h3>
  return (
    <div className="flex items-center gap-3 px-4 py-3">
      <Face name={e.kind === "job" ? sub : undefined} className="size-9" />
      <div className="min-w-0 flex-1">
        {e.job_id ? <button type="button" className="block max-w-full rounded-sm text-left underline-offset-4 hover:underline" onClick={() => openJob(e.job_id)}>{heading}</button> : heading}
        {text && <p className={cn("text-sm text-muted-foreground", said ? "whitespace-pre-line [overflow-wrap:anywhere]" : "truncate")}>{text}</p>}
        {e.kind === "ask" && e.state === "done" && <More label="Reply"><ReplyForm id={e.id} className="" /></More>}
      </div>
      <div className="flex shrink-0 gap-1 max-sm:flex-col">
        {e.actions.includes("retry") && <ActButton path="retry" body={{ id: e.id }}>Try again</ActButton>}
        {e.actions.includes("remove") && <Remove e={e} text={["queued", "parked"].includes(e.state) ? "Cancel" : "Clear"} />}
      </div>
    </div>
  )
}
