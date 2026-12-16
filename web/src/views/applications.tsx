import { useEffect, useRef, useState } from "react"
import { cn } from "cn"
import { PlusIcon } from "lucide-react"
import { Activity } from "@/components/activity"
import { ActButton, Empty, Help, More, PageTitle, WebLink } from "@/components/bits"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { day, fmt } from "@/lib/format"
import { STATUS } from "@/lib/jobs"
import { act, useData } from "@/lib/store"
import type { Application, State } from "@/lib/types"

const OUTCOMES = [["submitted", "Waiting"], ["replied", "Replied"], ["interview", "Interview"], ["offer", "Offer"], ["rejected", "Rejected"]]
// An answer is in ink and the rest stays quiet. The word itself says which answer.
const TINT: Record<string, string> = { submitted: "text-muted-foreground", rejected: "text-muted-foreground", interview: "border-foreground font-semibold", offer: "border-foreground font-semibold" }

export function Applications() {
  const list = useData((s) => s.applications)
  const outcomes = useData((s) => s.outcomes)
  return (
    <>
      <PageTitle>Applications</PageTitle>
      {list.length > 0 && <Activity applications={list} />}
      {outcomes.total.n > 0 && <Working o={outcomes} />}
      <Outside />
      {list.length ? (
        <section className="mt-3 overflow-hidden rounded-xl border bg-card shadow-soft">
          <Table className="max-md:block">
            <TableHeader className="max-md:hidden">
              <TableRow className="bg-sunk hover:bg-sunk">
                {["Role", "Applied", "Resume", "Outcome", "Note"].map((h) => <TableHead key={h} scope="col" className="first:pl-5 last:pr-5">{h}</TableHead>)}
              </TableRow>
            </TableHeader>
            <TableBody className="max-md:block">{list.map((a) => <Row key={a.job_id} a={a} />)}</TableBody>
          </Table>
        </section>
      ) : (
        <Empty title="No applications yet">They appear here once one is submitted, with the date and what came of it.</Empty>
      )}
    </>
  )
}

function Row({ a }: { a: Application }) {
  const [status, setStatus] = useState(a.status)
  useEffect(() => setStatus(a.status), [a.status])
  const note = useRef<HTMLInputElement>(null)
  useEffect(() => {
    if (note.current && note.current !== document.activeElement) note.current.value = a.note // never over what is being typed
  }, [a.note])
  return (
    <TableRow className="max-md:grid max-md:grid-cols-2 max-md:gap-x-3 max-md:gap-y-1 max-md:px-4 max-md:py-4">
      <TableCell className="py-3 max-md:col-span-2 max-md:p-0 md:pl-5">
        <WebLink url={a.url} className="font-semibold">{a.title}</WebLink>
        <div className="text-muted-foreground">{a.company}</div>
        {a.history.length > 1 && (
          <More label="History">
            <ul className="text-muted-foreground">{a.history.map((h, i) => <li key={i}>{day(h.date)}: {STATUS[h.status] ?? h.status}</li>)}</ul>
          </More>
        )}
      </TableCell>
      <TableCell className="whitespace-nowrap max-md:self-center max-md:p-0">{day(a.date)}</TableCell>
      <TableCell className="whitespace-nowrap max-md:p-0 max-md:text-right">
        {a.resume ? (
          <ActButton size="sm" path="resume" body={{ job_id: a.job_id }} aria-label={`Open the resume for ${a.title} at ${a.company}`} data-tip={a.resume === "sent" ? "The exact PDF you sent" : "May have been rebuilt since you applied"}>Open resume</ActButton>
        ) : (
          <span className="text-muted-foreground">Not saved</span>
        )}
      </TableCell>
      <TableCell className="max-md:p-0 max-md:pt-1 [&>div]:w-full">
        <NativeSelect
          aria-label={`Outcome at ${a.company}`}
          value={status}
          className={cn("min-w-32 font-medium", TINT[status])}
          onChange={async (e) => {
            setStatus(e.target.value)
            if (!(await act("outcome", { job_id: a.job_id, status: e.target.value }))) setStatus(a.status)
          }}
        >
          {OUTCOMES.map(([v, t]) => <NativeSelectOption key={v} value={v}>{t}</NativeSelectOption>)}
        </NativeSelect>
      </TableCell>
      <TableCell className="max-md:p-0 max-md:pt-1 md:w-[30%] md:pr-5">
        <Input
          ref={note}
          type="text"
          autoComplete="off"
          defaultValue={a.note}
          placeholder="Add a note"
          aria-label={`Note on ${a.company}`}
          onKeyDown={(e) => e.key === "Enter" && e.currentTarget.blur()}
          onBlur={(e) => e.currentTarget.value !== a.note && act("outcome", { job_id: a.job_id, note: e.currentTarget.value })}
        />
      </TableCell>
    </TableRow>
  )
}

/** An application made outside job-pilot. */
function Outside() {
  const [help, setHelp] = useState("")
  const [missing, setMissing] = useState<string[]>([])
  const [busy, setBusy] = useState(false)
  const form = useRef<HTMLFormElement>(null)
  const field = (id: string, label: string, type = "text", required = true) => (
    <div>
      <label htmlFor={"out-" + id} className="mb-1.5 block text-sm font-medium">{label}</label>
      <Input id={"out-" + id} name={id} type={type} autoComplete="off" aria-required={required} aria-invalid={missing.includes(id)} aria-describedby="out-h" />
    </div>
  )
  return (
    <More label="Add one you applied to yourself" className="mt-5">
      <form
        ref={form}
        noValidate
        className="rounded-xl border bg-card p-4 shadow-soft"
        onSubmit={async (ev) => {
          ev.preventDefault()
          const f = form.current!
          const v = (id: string) => (f.elements.namedItem(id) as HTMLInputElement).value.trim()
          const gone = ["company", "role"].filter((id) => !v(id))
          setMissing(gone)
          if (gone.length) {
            setHelp("Add the company and the role.")
            return (f.elements.namedItem(gone[0]) as HTMLInputElement).focus()
          }
          setBusy(true)
          if (await act("log", { company: v("company"), title: v("role"), url: v("posting") }, setHelp)) f.reset()
          setBusy(false)
        }}
      >
        <div className="grid items-end gap-3 md:grid-cols-[1fr_1fr_1.3fr_auto]">
          {field("company", "Company")}
          {field("role", "Role")}
          {field("posting", "Link (optional)", "url", false)}
          <Button type="submit" variant="outline" disabled={busy}><PlusIcon aria-hidden="true" /> Add it</Button>
        </div>
        <Help id="out-h" bad>{help}</Help>
      </form>
    </More>
  )
}

const SHOWN = 5

/** Who replies, by kind of job. Groups with too little behind them say so and stay grey. */
function Working({ o }: { o: State["outcomes"] }) {
  const t = o.total
  const counts = [["Got a reply", t.responded], ["Rejected", t.rejected], ["Silent", t.silent], ["Waiting", t.waiting]] as const
  return (
    <section className="mt-5">
      <div className="rounded-xl border bg-card p-5 shadow-soft">
        <div className="flex flex-wrap items-end justify-between gap-x-8 gap-y-4">
          <div>
            <h2 className="text-lg font-semibold wide">What’s working</h2>
            <p className="mt-0.5 text-sm text-muted-foreground">{t.enough ? `${t.rate}% replied, leaving out those still waiting.` : "More answers are needed before these numbers mean much."}</p>
          </div>
          <dl className="flex flex-wrap gap-x-7 gap-y-2">
            {counts.map(([text, n]) => (
              <div key={text} className="flex flex-col-reverse">
                <dt className="text-sm text-muted-foreground">{text}</dt>
                <dd><b className="text-2xl leading-tight font-bold wide">{fmt(n)}</b></dd>
              </div>
            ))}
          </dl>
        </div>
        <div className="mt-6 grid gap-x-8 gap-y-6 [grid-template-columns:repeat(auto-fit,minmax(min(100%,17rem),1fr))]">
          {o.groups.map((g) => (
            <div key={g.key}>
              <h3 className="mb-1.5 text-sm font-semibold">{g.title}</h3>
              <ul className="text-sm">
                {g.rows.slice(0, SHOWN).map((r) => (
                  <li key={r.name} tabIndex={0} data-tip={r.enough ? `${r.responded} of ${r.settled} got a reply${r.waiting ? `, ${r.waiting} still waiting` : ""}` : "too few to judge"} className={cn("-mx-2 rounded-md px-2 py-1.5 transition-colors hover:bg-sunk", !r.enough && "text-muted-foreground")}>
                    <span className="flex justify-between gap-3">
                      <span className="truncate">{r.name}</span>
                      <span className="whitespace-nowrap">{r.enough && <b className="font-semibold">{r.rate}%, </b>}n={fmt(r.n)}{!r.enough && <span className="sr-only">, too few to judge</span>}</span>
                    </span>
                    <span className="mt-1 block h-1.5 rounded-r-[4px] bg-muted" aria-hidden="true">
                      {r.enough && <i className="block h-full rounded-r-[4px] bg-chart" style={{ width: `${r.rate}%` }} />}
                    </span>
                  </li>
                ))}
              </ul>
              {!g.rows.length && <p className="text-sm text-muted-foreground">No numbers here yet</p>}
              {g.rows.length > SHOWN && <p className="mt-1 text-sm text-muted-foreground">and {fmt(g.rows.length - SHOWN)} more</p>}
            </div>
          ))}
        </div>
      </div>
    </section>
  )
}
