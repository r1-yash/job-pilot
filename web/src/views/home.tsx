import { useRef, useState } from "react"
import { cn } from "cn"
import { ArrowUpIcon, SearchIcon, StarIcon, ZapIcon } from "lucide-react"
import { AnimatePresence } from "motion/react"
import { Activity } from "@/components/activity"
import { ActButton, Empty, GroupTitle, Help } from "@/components/bits"
import { ApplyButton, Fit } from "@/components/job-bits"
import { Item, Line, NeedsCard, SetupCard, WorkingCard } from "@/components/queue-cards"
import { Button } from "@/components/ui/button"
import { fmt } from "@/lib/format"
import { SHOW } from "@/lib/jobs"
import { yours } from "@/lib/queue"
import { act, go, openJob, useData, type ViewName } from "@/lib/store"
import type { Entry, Job } from "@/lib/types"

export function Home() {
  const needs = useData((s) => s.queue.entries).filter(yours)
  const applications = useData((s) => s.applications)
  return (
    <>
      <h1 className="sr-only">Home</h1>
      <Command />
      <AnimatePresence initial={false}>
        {needs.length > 0 && (
          <section key="needs" className="mt-7">
            <GroupTitle count={needs.length}>Needs you</GroupTitle>
            <ul className="grid gap-4 [grid-template-columns:repeat(auto-fit,minmax(min(100%,25rem),1fr))]">
              <AnimatePresence initial={false}>
                {needs.map((e) => <Item key={e.id}>{e.kind === "setup" ? <SetupCard e={e} /> : <NeedsCard e={e} />}</Item>)}
              </AnimatePresence>
            </ul>
          </section>
        )}
      </AnimatePresence>
      <div className="mt-7"><Activity applications={applications} /></div>
      <div className="mt-8 grid items-start gap-x-7 gap-y-8 xl:grid-cols-[minmax(0,1fr)_21rem]">
        <Feed />
        <Aside />
      </div>
    </>
  )
}

// ---------------------------------------------------------------- asking Claude
function Command() {
  const [text, setText] = useState("")
  const [help, setHelp] = useState("")
  const [busy, setBusy] = useState(false)
  const area = useRef<HTMLTextAreaElement>(null)
  const form = useRef<HTMLFormElement>(null)
  const label = "Paste job links, or tell Claude what to do"

  async function send() {
    const parts = text.trim().split(/\s+/)
    setHelp("")
    if (!text.trim()) return area.current?.focus()
    setBusy(true)
    if (parts.every((p) => /^https?:\/\//i.test(p))) {
      const left: string[] = []
      let why = ""
      for (const url of parts) await act("add", { url }, (m) => { if (m) { left.push(url); why = m } })
      setText(left.join("\n")) // what didn't work stays, to be fixed
      setHelp(why)
    } else if (await act("task", { kind: "ask", text: text.trim() }, setHelp)) setText("")
    setBusy(false)
  }

  return (
    <section aria-label="Ask Claude">
      <form
        ref={form}
        noValidate
        onSubmit={(ev) => {
          ev.preventDefault()
          if (!busy) send()
        }}
        className="flex items-end gap-2 rounded-xl border-[1.5px] border-input bg-card p-2 pl-4 shadow-soft transition-colors duration-150 focus-within:border-foreground"
      >
          <label htmlFor="cmd" className="sr-only">{label}</label>
          <textarea
            id="cmd"
            ref={area}
            rows={1}
            value={text}
            placeholder={label}
            aria-describedby="cmd-help"
            className="field-sizing-content max-h-44 min-h-11 min-w-0 flex-1 resize-none bg-transparent py-2.5 text-[1.0625rem] leading-6 outline-none placeholder:text-muted-foreground"
            onChange={(e) => setText(e.target.value)}
            onKeyDown={(ev) => {
              if (ev.key === "Enter" && !ev.shiftKey && !ev.nativeEvent.isComposing) {
                ev.preventDefault()
                form.current?.requestSubmit()
              }
            }}
          />
          <Button type="submit" size="lg" disabled={busy} className="max-sm:px-3.5">
            <span className="max-sm:sr-only">Send</span>
            <ArrowUpIcon className="size-5" aria-hidden="true" />
          </Button>
      </form>
      <Help id="cmd-help" bad>{help}</Help>
      <Quick say={setHelp} />
    </section>
  )
}

function Quick({ say }: { say: (m: string) => void }) {
  const entries = useData((s) => s.queue.entries)
  const unrated = useData((s) => s.jobs.filter((j) => j.status === "found").length)
  const [count, setCount] = useState(5)
  const busy = (k: string) => entries.some((e) => e.kind === k && ["queued", "working", "needs_you"].includes(e.state))
  const name = (k: string, text: string) => (busy(k) ? text + ": queued" : text)
  return (
    <div className="mt-3 flex flex-wrap gap-2">
      <span className="inline-flex">
        <ActButton path="task" body={{ kind: "run", count }} say={say} disabled={busy("run")} className="rounded-r-none border-r-0">
          <ZapIcon aria-hidden="true" /> {name("run", "Apply to the best")}
        </ActButton>
        <select aria-label="How many" value={count} onChange={(e) => setCount(+e.target.value)} className="h-9 rounded-r-md border bg-card px-2 text-sm font-semibold transition-colors hover:bg-accent max-md:min-h-11">
          {[1, 3, 5, 10, 20].map((v) => <option key={v} value={v}>{v}</option>)}
        </select>
      </span>
      <ActButton path="task" body={{ kind: "find" }} say={say} disabled={busy("find")}>
        <SearchIcon aria-hidden="true" /> {name("find", "Find new jobs")}
      </ActButton>
      {unrated > 0 && (
        <ActButton path="task" body={{ kind: "triage" }} say={say} disabled={busy("triage")}>
          <StarIcon aria-hidden="true" /> {name("triage", `Rate ${fmt(unrated)} new job${unrated > 1 ? "s" : ""}`)}
        </ActButton>
      )}
    </div>
  )
}

// ---------------------------------------------------------------- the queue
function Group({ title, list, lines, children }: { title: string; list: Entry[]; lines?: boolean; children: (e: Entry) => React.ReactNode }) {
  if (!list.length) return null
  return (
    <section>
      <GroupTitle count={list.length}>{title}</GroupTitle>
      <ul className={lines ? "divide-y overflow-hidden rounded-xl border bg-card shadow-soft" : "grid gap-4"}>
        <AnimatePresence initial={false}>{list.map((e) => <Item key={e.id}>{children(e)}</Item>)}</AnimatePresence>
      </ul>
    </section>
  )
}
const line = (e: Entry) => <Line e={e} />

function Feed() {
  const all = useData((s) => s.queue.entries)
  const working = all.filter((e) => !yours(e) && ["working", "submitting"].includes(e.state))
  const next = all.filter((e) => ["queued", "parked"].includes(e.state))
  const ended = (...states: string[]) => all.filter((e) => states.includes(e.state)).sort((a, b) => (a.updated < b.updated ? 1 : -1))
  const sent = ended("submitted"), over = ended("done", "failed")
  if (!working.length && !next.length && !sent.length && !over.length && !all.some(yours))
    return <Empty title="Nothing running">Find new jobs, apply to your best matches, or paste a link above. Progress shows up here.</Empty>
  return (
    <div className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-7">
      <Group title="Working on it" list={working}>{(e) => <WorkingCard e={e} />}</Group>
      <Group title="Up next" list={next} lines>{line}</Group>
      <Group title="Sent" list={sent.slice(0, 5)} lines>{line}</Group>
      <Group title="Finished" list={over.slice(0, 8)} lines>{line}</Group>
    </div>
  )
}

// ---------------------------------------------------------------- the search at a glance
function Aside() {
  const jobs = useData((s) => s.jobs)
  const applied = useData((s) => s.applications.length)
  const best = useData((s) => s.best)
  const n = (f: (j: Job) => boolean) => jobs.filter(f).length
  const rows: [string, number, ViewName, string?][] = [
    ["Not rated yet", n((j) => j.status === "found"), "jobs", "new"],
    ["Good matches", n(SHOW.good[1]), "jobs", "good"],
    ["Applied", applied, "applications"],
    ["Interviews", n((j) => j.status === "interview"), "applications"],
    ["Offers", n((j) => j.status === "offer"), "applications"],
  ]
  const tops = best.slice(0, 5).flatMap((id) => jobs.find((j) => j.job_id === id) ?? [])
  return (
    <aside aria-label="Your search" className="grid min-w-0 grid-cols-[minmax(0,1fr)] gap-7 md:max-xl:grid-cols-2">
      <section>
        <GroupTitle>Your search</GroupTitle>
        <div className="rounded-xl border bg-card p-2 shadow-soft">
          {rows.map(([text, value, to, show]) => (
            <button key={text} type="button" onClick={() => go(to, show ? { show, q: "" } : {})} className="flex w-full items-baseline justify-between rounded-md px-3 py-2 text-left transition-colors outline-offset-[-2px] hover:bg-accent">
              <span className="text-muted-foreground">{text}</span>
              <b className={cn("text-xl font-bold wide", !value && "text-muted-foreground")}>{fmt(value)}</b>
            </button>
          ))}
        </div>
      </section>
      {tops.length > 0 && (
        <section>
          <GroupTitle>Best matches</GroupTitle>
          <ul className="divide-y overflow-hidden rounded-xl border bg-card shadow-soft">
            {tops.map((j) => (
              <li key={j.job_id} className="flex items-center gap-3 px-4 py-3">
                <Fit job={j} />
                <button type="button" onClick={() => openJob(j.job_id)} className="group/job min-w-0 flex-1 rounded-sm text-left">
                  <h3 className="truncate font-semibold underline-offset-4 group-hover/job:underline">{j.title}</h3>
                  <p className="truncate text-sm text-muted-foreground">{j.company}</p>
                </button>
                <ApplyButton job={j} />
              </li>
            ))}
          </ul>
        </section>
      )}
    </aside>
  )
}
