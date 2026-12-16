import { useEffect, useMemo, useRef } from "react"
import { cn } from "cn"
import { Badge } from "@/components/ui/badge"
import { fmt, plural } from "@/lib/format"
import type { Application } from "@/lib/types"

const key = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`
const after = (d: Date, n: number) => {
  const x = new Date(d)
  x.setDate(x.getDate() + n)
  return x
}
const HEAT = ["bg-heat-0", "bg-heat-1", "bg-heat-2", "bg-heat-3", "bg-heat-4"]
const heat = (n: number) => HEAT[n === 0 ? 0 : n < 2 ? 1 : n < 4 ? 2 : n < 8 ? 3 : 4]

function year(applications: Application[], date: string) {
  const now = new Date(date)
  now.setHours(12, 0, 0, 0)
  const count: Record<string, number> = {}
  for (const a of applications) if (a.date) count[a.date] = (count[a.date] || 0) + 1
  const monday = after(now, -((now.getDay() + 6) % 7))
  const first = after(monday, -52 * 7)
  const from = key(first), today = key(now)
  const days = Object.entries(count).filter(([d]) => d >= from && d <= today)
  const sum = (l: [string, number][]) => l.reduce((n, [, c]) => n + c, 0)
  let streak = 0
  for (let d = count[today] ? now : after(now, -1); count[key(d)]; d = after(d, -1)) streak++
  let month = -1
  const weeks = Array.from({ length: 53 }, (_, w) => {
    const start = after(first, w * 7), m = start.getMonth()
    const name = m !== month && w < 51 && (w > 0 || start.getDate() < 15) ? start.toLocaleDateString("en-GB", { month: "short" }) : ""
    month = m
    return {
      name,
      days: Array.from({ length: 7 }, (_, i) => {
        const k = key(after(start, i)), c = count[k] || 0
        const on = new Date(k + "T12:00").toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" })
        return k > today ? null : { k, c, tip: `${c || "No"} application${c === 1 ? "" : "s"} on ${on}` }
      }),
    }
  })
  return { weeks, total: sum(days), week: sum(days.filter(([d]) => d >= key(monday))), top: Math.max(0, ...days.map(([, c]) => c)), streak }
}

/** Hides a month's name once its first letter has scrolled out, so none is cut in half. */
function whole(b: HTMLElement) {
  const edge = b.getBoundingClientRect().left
  for (const m of b.querySelectorAll<HTMLElement>("[data-month]")) m.style.visibility = m.getBoundingClientRect().left < edge ? "hidden" : ""
}

/** Applications per day over the last year, counted from the submissions log's dates. */
export function Activity({ applications }: { applications: Application[] }) {
  const date = new Date().toDateString()
  const y = useMemo(() => year(applications, date), [applications, date])
  const box = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const b = box.current
    if (!b) return
    b.scrollLeft = b.scrollWidth // the newest weeks first on a narrow screen
    whole(b)
  }, [])
  return (
    <section aria-label="Applications in the last year">
      <div className="rounded-xl border bg-card shadow-soft grid gap-x-8 gap-y-5 p-5 lg:grid-cols-[13rem_minmax(0,1fr)]">
        <div>
          <h2 className="text-sm font-medium text-muted-foreground">Applications in the last year</h2>
          <p className="mt-1 flex flex-wrap items-center gap-2.5">
            <b className="text-[2.75rem] leading-none font-extrabold wide">{fmt(y.total)}</b>
            {y.week > 0 && <Badge variant="strong">+{y.week} this week</Badge>}
          </p>
          <dl className="mt-4 flex gap-6 text-sm">
            <div><dt className="text-muted-foreground">Best day</dt><dd className="text-base font-semibold">{y.top}</dd></div>
            <div><dt className="text-muted-foreground">Streak</dt><dd className="text-base font-semibold">{plural(y.streak, "day")}</dd></div>
          </dl>
        </div>
        <div className="min-w-0">
          <div ref={box} onScroll={(e) => whole(e.currentTarget)} tabIndex={0} role="group" aria-label="Days, scrolls sideways" className="overflow-x-auto rounded-sm [scrollbar-width:none]">
            <div role="img" aria-label={`${y.total} applications in the last year, at most ${y.top} in a day`} className="grid min-w-[46rem] auto-cols-[minmax(11px,1fr)] grid-flow-col gap-[3px] p-[3px]">
              {y.weeks.map((w, i) => (
                <div key={i} className="grid gap-[3px]">
                  <span data-month className="h-4 w-0 text-[11px] leading-4 whitespace-nowrap text-muted-foreground">{w.name}</span>
                  {w.days.map((d, n) => d ? <i key={d.k} data-tip={d.tip} className={cn("aspect-square rounded-[2px] outline-offset-1 outline-foreground hover:outline-2", heat(d.c))} /> : <i key={n} className="aspect-square" />)}
                </div>
              ))}
            </div>
          </div>
          <p className="mt-2 flex items-center justify-end gap-1 text-xs text-muted-foreground" aria-hidden="true">
            Less {HEAT.map((h) => <i key={h} className={cn("size-[11px] rounded-[2px]", h)} />)} More
          </p>
        </div>
      </div>
    </section>
  )
}
