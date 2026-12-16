import { useState } from "react"
import { cn } from "cn"
import { ArrowDownIcon, ArrowUpIcon, SearchIcon } from "lucide-react"
import { AnimatePresence, motion } from "motion/react"
import { Empty, Face, PageTitle } from "@/components/bits"
import { ApplyButton, Fit } from "@/components/job-bits"
import { Badge } from "@/components/ui/badge"
import { Button } from "@/components/ui/button"
import { Checkbox } from "@/components/ui/checkbox"
import { Input } from "@/components/ui/input"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { fmt, plural } from "@/lib/format"
import { APPLIED, PROGRESS, queued, RATING, SHOW, shown, STATUS } from "@/lib/jobs"
import { act, go, openJob, setView, useData, useStore } from "@/lib/store"
import type { Job } from "@/lib/types"

const PAGE = 15
type Sort = { by: "role" | "fit"; down: boolean }

export function Jobs() {
  const all = useData((s) => s.jobs)
  const entries = useData((s) => s.queue.entries)
  const q = useStore((s) => s.view.q)
  const show = useStore((s) => shown(s.view.show))
  const [sort, setSort] = useState<Sort>({ by: "fit", down: true })
  const [at, setAt] = useState(0)
  const [picks, setPicks] = useState<ReadonlySet<string>>(new Set())
  const [busy, setBusy] = useState(false)

  const find = q.trim().toLowerCase()
  const value = sort.by === "fit" ? (j: Job) => (j.fit_score === "" ? -1 : +j.fit_score) : (j: Job) => (j.company + j.title).toLowerCase()
  const rows = all
    .filter((j) => SHOW[show][1](j) && (!find || `${j.company} ${j.title} ${j.location}`.toLowerCase().includes(find)))
    .sort((a, b) => {
      const x = value(a), y = value(b)
      return (x < y ? -1 : x > y ? 1 : 0) * (sort.down ? -1 : 1)
    })
  const free = (j: Job) => !APPLIED.includes(j.status) && !queued(entries, j.job_id)
  const picked = all.filter((j) => picks.has(j.job_id) && free(j)).map((j) => j.job_id)
  const pages = Math.max(1, Math.ceil(rows.length / PAGE))
  const page = Math.min(at, pages - 1)
  const now = rows.slice(page * PAGE, (page + 1) * PAGE)
  const can = now.filter(free).map((j) => j.job_id)
  const onPage = can.filter((id) => picks.has(id)).length

  const turn = (n: number) => {
    setAt(n)
    scrollTo(0, 0)
  }
  const filter = (more: { q?: string; show?: string }) => {
    setAt(0)
    setView(more)
  }
  const pick = (ids: string[], on: boolean) => {
    const next = new Set(picks)
    for (const id of ids) on ? next.add(id) : next.delete(id)
    setPicks(next)
  }
  const head = (text: string, by: Sort["by"], className?: string) => {
    const on = sort.by === by
    const Arrow = sort.down ? ArrowDownIcon : ArrowUpIcon
    return (
      <TableHead scope="col" className={className} aria-sort={on ? (sort.down ? "descending" : "ascending") : undefined}>
        <button
          type="button"
          className={cn("inline-flex items-center gap-1 rounded-sm py-1 hover:text-foreground", on && "text-foreground")}
          onClick={() => {
            setSort(on ? { by, down: !sort.down } : { by, down: by === "fit" })
            setAt(0)
          }}
        >
          {text} {on && <Arrow className="size-3.5" aria-hidden="true" />}
        </button>
      </TableHead>
    )
  }

  return (
    <>
      <PageTitle>Jobs</PageTitle>
      <section className="overflow-clip rounded-xl border bg-card shadow-soft">
        <div className="flex flex-wrap items-center justify-between gap-3 p-4">
          <p aria-live="polite" className="text-lg font-bold wide">{plural(rows.length, "job")}</p>
          <div className="relative w-full sm:w-80">
            <SearchIcon className="pointer-events-none absolute top-1/2 left-3.5 size-4 -translate-y-1/2 text-muted-foreground" aria-hidden="true" />
            <label htmlFor="q" className="sr-only">Search jobs</label>
            <Input id="q" type="search" autoComplete="off" placeholder="Search company, role or place" className="pl-10" value={q} onChange={(e) => filter({ q: e.target.value })} />
          </div>
        </div>
        <div role="group" aria-label="Show" className="flex gap-1 overflow-x-auto px-4 pb-4 [scrollbar-width:none]">
          {Object.entries(SHOW).map(([k, [text, f]]) => (
            <button
              key={k}
              type="button"
              aria-pressed={k === show}
              onClick={() => filter({ show: k })}
              className="relative isolate flex h-9 shrink-0 items-center gap-1.5 rounded-md px-3 text-sm font-medium text-muted-foreground outline-offset-[-2px] transition-colors hover:text-foreground aria-pressed:text-primary-foreground max-md:h-11"
            >
              {k === show && <motion.span layoutId="filter" className="absolute inset-0 -z-10 rounded-md bg-primary" />}
              {text} <span>{fmt(all.filter(f).length)}</span>
            </button>
          ))}
        </div>
        {!rows.length ? (
          <Empty
            className="m-4 mt-0"
            title={all.length ? "No jobs here" : "No jobs yet"}
            action={<Button type="button" variant="outline" onClick={() => (all.length ? filter({ q: "", show: "all" }) : go("home"))}>{all.length ? "Show all jobs" : "Go to home"}</Button>}
          >
            {all.length ? "Nothing fits this filter and search." : "Find new jobs from the companies you follow, or paste a link on the home page."}
          </Empty>
        ) : (
          <Table className="table-fixed">
            <TableHeader>
              <TableRow className="border-t bg-sunk hover:bg-sunk">
                <TableHead className="w-12 pl-4 max-sm:w-10">
                  <Checkbox aria-label="Select this page" disabled={!can.length} checked={onPage > 0 && (onPage === can.length || "indeterminate")} onCheckedChange={(v) => pick(can, v === true)} />
                </TableHead>
                {head("Job", "role")}
                <TableHead scope="col" className="w-32 max-md:hidden">Rating</TableHead>
                {head("Fit", "fit", "w-18 max-sm:w-14")}
                <TableHead scope="col" className="w-34 max-lg:hidden">Progress</TableHead>
                <TableHead scope="col" className="w-30 pr-4 max-sm:w-22 max-sm:pr-3"><span className="sr-only">Apply</span></TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {now.map((j) => (
                <TableRow key={j.job_id} data-state={picked.includes(j.job_id) ? "selected" : undefined}>
                  <TableCell className="pl-4">
                    <Checkbox aria-label={`Select ${j.title} at ${j.company}`} disabled={!free(j)} checked={picked.includes(j.job_id)} onCheckedChange={(v) => pick([j.job_id], v === true)} />
                  </TableCell>
                  <TableCell>
                    <div className="flex items-center gap-3">
                      <Face name={j.company} className="max-md:hidden" />
                      <button type="button" title={j.notes || undefined} onClick={() => openJob(j.job_id)} className="group/job min-w-0 flex-1 rounded-sm py-0.5 text-left">
                        <h2 className="font-semibold underline-offset-4 group-hover/job:underline max-sm:line-clamp-2 sm:truncate">{j.title}</h2>
                        <p className="truncate text-muted-foreground">{[j.company, j.location].filter(Boolean).join(", ")}</p>
                      </button>
                    </div>
                  </TableCell>
                  <TableCell className="max-md:hidden"><Badge variant={RATING[j.verdict]?.[1]}>{RATING[j.verdict]?.[0] ?? "Not rated"}</Badge></TableCell>
                  <TableCell><Fit job={j} /></TableCell>
                  <TableCell className="max-lg:hidden">{!["found", "triaged", "skipped"].includes(j.status) && <Badge variant={PROGRESS[j.status]}>{STATUS[j.status] ?? j.status}</Badge>}</TableCell>
                  <TableCell className="pr-4 text-right max-sm:pr-3"><ApplyButton job={j} /></TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
        {pages > 1 && <Pages page={page} pages={pages} turn={turn} />}
      </section>
      <AnimatePresence>
        {picked.length > 0 && (
          <motion.div
            initial={{ opacity: 0, y: 8 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 8 }}
            className="sticky bottom-20 z-20 mx-auto mt-4 flex max-w-xl items-center justify-between gap-3 rounded-xl border border-input bg-card p-2.5 pl-5 shadow-soft md:bottom-5"
          >
            <span className="font-semibold">{picked.length} selected</span>
            <div className="flex gap-2">
              <Button type="button" variant="ghost" onClick={() => setPicks(new Set())}>Clear</Button>
              <Button
                type="button"
                variant="start"
                disabled={busy}
                onClick={async () => {
                  setBusy(true)
                  for (const job_id of picked) await act("apply", { job_id })
                  setPicks(new Set())
                  setBusy(false)
                }}
              >
                Apply to {picked.length}
              </Button>
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </>
  )
}

function Pages({ page, pages, turn }: { page: number; pages: number; turn: (n: number) => void }) {
  const near = [...new Set([0, page - 1, page, page + 1, pages - 1])].filter((n) => n >= 0 && n < pages)
  return (
    <nav aria-label="Pages of jobs" className="flex items-center justify-between gap-2 border-t px-4 py-3">
      <Button type="button" variant="outline" disabled={page === 0} onClick={() => turn(page - 1)}>Previous</Button>
      <div className="flex items-center gap-1 max-sm:hidden">
        {near.map((n, i) => (
          <span key={n} className="flex items-center gap-1">
            {i > 0 && n - near[i - 1] > 1 && <span className="px-1 text-muted-foreground">…</span>}
            <Button type="button" variant={n === page ? "secondary" : "ghost"} aria-label={`Page ${n + 1}`} aria-current={n === page ? "page" : undefined} className="min-w-9" onClick={() => turn(n)}>{n + 1}</Button>
          </span>
        ))}
      </div>
      <span className="text-sm text-muted-foreground sm:hidden">{page + 1} of {pages}</span>
      <Button type="button" variant="outline" disabled={page === pages - 1} onClick={() => turn(page + 1)}>Next</Button>
    </nav>
  )
}
