import { useEffect, useState, type ReactNode } from "react"
import { CheckIcon, ExternalLinkIcon, FileTextIcon, XIcon } from "lucide-react"
import { motion } from "motion/react"
import { ActButton, Face, Help } from "@/components/bits"
import { ApplyButton, Fit } from "@/components/job-bits"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet"
import { call } from "@/lib/api"
import { safeUrl } from "@/lib/format"
import { RATING } from "@/lib/jobs"
import { notice, openJob, useStore } from "@/lib/store"
import type { JobFiles } from "@/lib/types"

const TABS = { triage: "Rating", answers: "Form answers", posting: "Job posting" } as const
type Tab = keyof typeof TABS

/** One job: its rating, form answers and posting, from the files in its folder. */
export function JobSheet() {
  const id = useStore((s) => s.job)
  const [got, setGot] = useState<{ id: string; files: JobFiles } | null>(null)
  useEffect(() => {
    if (!id) return
    let gone = false
    call<JobFiles>("job", { job_id: id }).then(
      (files) => void (gone || setGot({ id, files })),
      (e: Error) => {
        if (gone) return
        openJob(null)
        notice(e.message, true)
      }
    )
    return () => void (gone = true)
  }, [id])
  return (
    <Sheet open={!!id && got?.id === id} onOpenChange={(open) => !open && openJob(null)}>
      <SheetContent className="w-full gap-0 overflow-y-auto p-6 sm:max-w-[42rem] sm:p-8" showCloseButton={false}>
        {got && <Details key={got.id} id={got.id} files={got.files} />}
      </SheetContent>
    </Sheet>
  )
}

function Details({ id, files }: { id: string; files: JobFiles }) {
  const job = useStore((s) => s.data?.jobs.find((j) => j.job_id === id))
  const tabs = (Object.keys(TABS) as Tab[]).filter((t) => files.docs[t])
  const [tab, setTab] = useState<Tab>(tabs[0] ?? "triage")
  const [help, setHelp] = useState("")
  if (!job) return <SheetTitle>This job is no longer tracked</SheetTitle>
  const href = safeUrl(job.url)
  const rating = RATING[job.verdict]
  return (
    <>
      <div className="flex items-start gap-4">
        <Face name={job.company} className="size-13 text-xl" />
        <div className="min-w-0 flex-1">
          <SheetTitle className="text-[1.375rem] leading-tight font-bold [overflow-wrap:anywhere] wide">{job.title}</SheetTitle>
          <SheetDescription className="mt-0.5 text-[0.9375rem]">{[job.company, job.location].filter(Boolean).join(", ")}</SheetDescription>
          <p className="mt-2.5 flex items-center gap-3 empty:hidden">
            {rating && <Badge variant={rating[1]}>{rating[0]}</Badge>}
            <Fit job={job} />
          </p>
        </div>
        <Button type="button" variant="ghost" size="icon" aria-label="Close" className="-mt-1.5 -mr-1.5 max-md:size-11" onClick={() => openJob(null)}><XIcon aria-hidden="true" /></Button>
      </div>
      <div className="mt-5 flex flex-wrap items-center gap-2">
        <ApplyButton job={job} variant="start" onSent={() => openJob(null)} />
        {files.resume && (
          <ActButton path="resume" body={{ job_id: id }} say={setHelp}>
            <FileTextIcon aria-hidden="true" /> {files.resume === "sent" ? "Open the resume you sent" : "Open the resume"}
          </ActButton>
        )}
        {href && <Button asChild variant="outline"><a href={href} target="_blank" rel="noopener noreferrer"><ExternalLinkIcon aria-hidden="true" /> See the posting</a></Button>}
      </div>
      <Help bad>{help}</Help>
      {job.notes && <p className="mt-5 rounded-lg bg-sunk px-4 py-3">{job.notes}</p>}
      {tabs.length ? (
        <>
          <div role="group" aria-label="File" className="mt-6 flex gap-6 border-b">
            {tabs.map((t) => (
              <button key={t} type="button" aria-pressed={t === tab} onClick={() => setTab(t)} className="relative h-11 rounded-t-sm text-sm font-medium text-muted-foreground transition-colors hover:text-foreground aria-pressed:font-semibold aria-pressed:text-foreground">
                {TABS[t]}
                {t === tab && <motion.span layoutId="tab" className="absolute inset-x-0 -bottom-px h-0.5 bg-foreground" />}
              </button>
            ))}
          </div>
          <motion.div key={tab} initial={{ opacity: 0 }} animate={{ opacity: 1 }} className="pt-4"><Prose text={files.docs[tab]} /></motion.div>
        </>
      ) : (
        <p className="mt-6 text-muted-foreground">No files for this job yet. They appear once Claude has rated it.</p>
      )}
    </>
  )
}

const clean = (s: string) => s.replace(/\*\*|`/g, "")

/** Just enough Markdown to read these files. The text is a job board's or Claude's, and stays text. */
function Prose({ text }: { text: string }) {
  const out: ReactNode[] = []
  let table: string[][] | null = null
  const endTable = () => {
    if (!table) return
    const rows = table
    out.push(
      <table key={out.length} className="my-3 w-full text-sm">
        <tbody>
          {rows.map((r, i) => <tr key={i} className="border-b last:border-0">{r.map((c, k) => <td key={k} className={i === 0 ? "py-2 pr-3 font-medium text-muted-foreground" : "py-2 pr-3 align-top first:font-medium"}>{i > 0 && k > 0 ? <Verdict text={c} /> : c}</td>)}</tr>)}
        </tbody>
      </table>
    )
    table = null
  }
  for (const raw of text.replace(/<!--[\s\S]*?-->/g, "").split("\n")) {
    const l = raw.trim()
    if (/^\|.*\|$/.test(l)) {
      const cells = l.slice(1, -1).split("|").map((c) => clean(c.trim()))
      if (!cells.every((c) => /^:?-*:?$/.test(c))) (table ??= []).push(cells)
      continue
    }
    endTable()
    if (!l || /^-{3,}$/.test(l)) continue
    const head = l.match(/^#+\s+(.*)/), item = l.match(/^[-*]\s+(?:\[( |x)\]\s+)?(.*)/i), key = out.length
    if (head) out.push(<h3 key={key} className="mt-6 mb-1.5 text-[1.0625rem] font-semibold wide first:mt-0">{clean(head[1])}</h3>)
    else if (item)
      out.push(
        <p key={key} className="my-1 flex gap-2.5">
          <span className="grid h-6 w-4 shrink-0 place-items-center">
            {item[1] == null ? <i className="size-1.5 rounded-full bg-input" /> : item[1] === " " ? <XIcon className="size-4 text-muted-foreground" aria-label="No:" /> : <CheckIcon className="size-4 text-foreground" aria-label="Yes:" />}
          </span>
          <span className="min-w-0">{clean(item[2])}</span>
        </p>
      )
    else out.push(<p key={key} className="my-2">{clean(l)}</p>)
  }
  endTable()
  return <div className="leading-relaxed [overflow-wrap:anywhere]">{out}</div>
}

/** A cell that says only yes or no gets a frame. Its words stay. */
function Verdict({ text }: { text: string }) {
  const tone = /^(yes|✓|✅)$/i.test(text) ? "strong" : /^(no|✗|❌|partly)$/i.test(text) ? "plain" : null
  return tone ? <Badge variant={tone}>{text}</Badge> : text
}
