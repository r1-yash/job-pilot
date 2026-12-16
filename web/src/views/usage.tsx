import type { ReactNode } from "react"
import { Empty, GroupTitle, PageTitle } from "@/components/bits"
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table"
import { compact, day, fmt, words } from "@/lib/format"
import { useData } from "@/lib/store"
import type { State, Tokens } from "@/lib/types"

const fresh = (t: Tokens) => t.input + t.output + t.cache_write

export function Usage() {
  const t = useData((s) => s.tokens)
  if (!t.available || t.loading || !t.days.length)
    return (
      <>
        <PageTitle>Usage</PageTitle>
        {!t.available ? (
          <Empty title="Token use is not available">{t.reason || "Claude Code’s session logs could not be read. Everything else on this page still works."}</Empty>
        ) : t.loading ? (
          <p className="text-muted-foreground">Reading Claude Code’s session logs…</p>
        ) : (
          <Empty title="No token use yet">It shows here after the first job-pilot run in Claude Code.</Empty>
        )}
      </>
    )
  return (
    <>
      <PageTitle lead="Only job-pilot work, and approximate. New counts input, output and cache writes. Re-read is earlier chat Claude goes over again, which costs far less; a separate session for this page keeps it low.">Usage</PageTitle>
      <section className="rounded-xl border bg-card p-5 shadow-soft">
        <h2 className="mb-3 text-sm font-medium text-muted-foreground">New tokens per day</h2>
        <Chart days={t.days.slice(-30)} />
      </section>
      <div className="mt-8 grid items-start gap-8 xl:grid-cols-2">
        <section className="min-w-0">
          <GroupTitle>By job</GroupTitle>
          <Counts first="Work" rows={t.work.map((x) => ({ key: x.name, name: x.company ? <><b className="font-semibold">{x.title}</b><div className="text-muted-foreground">{x.company}</div></> : <b className="font-semibold">{words(x.name)}</b>, t: x }))} />
        </section>
        <section className="min-w-0">
          <GroupTitle>By day</GroupTitle>
          <Counts first="Day" rows={[...t.days].reverse().map((x) => ({ key: x.date, name: day(x.date), t: x }))} />
        </section>
      </div>
    </>
  )
}

function Counts({ first, rows }: { first: string; rows: { key: string; name: ReactNode; t: Tokens }[] }) {
  return (
    <div className="overflow-hidden rounded-xl border bg-card shadow-soft">
      <Table>
        <TableHeader>
          <TableRow className="bg-sunk hover:bg-sunk">
            <TableHead scope="col" className="pl-5">{first}</TableHead>
            {["New", "Output", "Re-read"].map((h) => <TableHead key={h} scope="col" className="text-right last:pr-5">{h}</TableHead>)}
          </TableRow>
        </TableHeader>
        <TableBody>
          {rows.map(({ key, name, t }) => (
            <TableRow key={key}>
              <TableCell className="py-2.5 pl-5 [overflow-wrap:anywhere]">{name}</TableCell>
              {[fresh(t), t.output, t.cache_read].map((v, i) => <TableCell key={i} data-tip={fmt(v)} className="text-right whitespace-nowrap tabular-nums last:pr-5">{compact(v)}</TableCell>)}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  )
}

function Chart({ days }: { days: State["tokens"]["days"] }) {
  const max = Math.max(...days.map(fresh), 1)
  const step = [1, 2, 2.5, 5, 10].map((m) => m * 10 ** Math.floor(Math.log10(max / 3))).find((s) => max / s <= 4) || max
  const top = Math.ceil(max / step) * step
  const ticks = Array.from({ length: Math.round(top / step) + 1 }, (_, i) => i * step).reverse()
  const peak = days.findIndex((d) => fresh(d) === max) // the one bar that carries its number
  const every = Math.ceil(days.length / 7)
  return (
    <div role="img" aria-label={`New tokens per day, the most being ${compact(max)}`} className="grid grid-cols-[auto_minmax(0,1fr)] gap-x-3 pt-4 text-xs text-muted-foreground">
      <div className="flex h-52 flex-col justify-between text-right tabular-nums">{ticks.map((v) => <span key={v} className="h-0 leading-0">{compact(v)}</span>)}</div>
      <div className="relative h-52">
        <div className="absolute inset-0 flex flex-col justify-between">{ticks.map((v) => <i key={v} className="h-0 border-t" />)}</div>
        <div className="absolute inset-0 flex">
          {days.map((d, i) => (
            <div key={d.date} data-tip={`${fmt(fresh(d))} new tokens on ${day(d.date)}`} className="group/bar relative flex h-full flex-1 items-end justify-center">
              <i style={{ height: `${(100 * fresh(d)) / top}%` }} className="block w-[66%] max-w-6 rounded-t-[4px] bg-chart group-hover/bar:bg-foreground" />
              {i === peak && <span style={{ bottom: `${(100 * max) / top}%` }} className="absolute left-1/2 mb-1 -translate-x-1/2 bg-card px-1 leading-none font-semibold text-foreground">{compact(max)}</span>}
            </div>
          ))}
        </div>
      </div>
      <span />
      <div className="mt-2 flex">{days.map((d, i) => <span key={d.date} className="w-0 flex-1 text-center whitespace-nowrap">{i % every === 0 && <span className="-mx-6 inline-block max-sm:nth-[1]:text-[10px]">{day(d.date)}</span>}</span>)}</div>
    </div>
  )
}
