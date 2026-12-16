import { useEffect, useRef } from "react"
import { cn } from "cn"
import { CheckIcon } from "lucide-react"
import { animate, motion, useMotionValue, useTransform } from "motion/react"
import { Plane, PLANE } from "@/components/plane"
import { useStill } from "@/lib/motion"

// The climb, as one curve. The three waypoints sit over the middle of the three columns of text below.
const A = [40, 100], B = [300, 96], C = [560, 20]
const point = (t: number) => [0, 1].map((k) => (1 - t) ** 2 * A[k] + 2 * t * (1 - t) * B[k] + t * t * C[k])
const angle = (t: number) => {
  const [dx, dy] = [0, 1].map((k) => 2 * (1 - t) * (B[k] - A[k]) + 2 * t * (C[k] - B[k]))
  return (Math.atan2(dy, dx) * 180) / Math.PI
}
const STOPS = [100, 300, 500].map((x) => (x - 40) / 520)
const ROUTE = `M${A}Q${B} ${C}`

/** Setup as a flight with three waypoints. The plane stands at the step you are on. */
export function FlightPath({ steps, at, className }: { steps: [string, string][]; at: number; className?: string }) {
  const plane = useRef<SVGGElement>(null)
  const still = useStill()
  const t = useMotionValue(STOPS[at])
  const flown = useTransform(t, (v) => 1 - v)
  useEffect(() => {
    const put = (v: number) => {
      const [x, y] = point(v)
      plane.current?.setAttribute("transform", `translate(${x.toFixed(2)} ${y.toFixed(2)}) rotate(${angle(v).toFixed(2)})`)
    }
    put(t.get())
    return t.on("change", put)
  }, [t])
  useEffect(() => {
    if (still) return t.jump(STOPS[at])
    const flight = animate(t, STOPS[at], { duration: 0.24, ease: "easeOut" })
    return () => flight.stop()
  }, [t, at, still])

  return (
    <div className={className}>
      <svg viewBox="0 0 600 124" className="block w-full overflow-visible" aria-hidden="true">
        <path d={ROUTE} fill="none" stroke="var(--input)" strokeWidth="2" strokeDasharray="1 8" strokeLinecap="round" />
        <motion.path d={ROUTE} fill="none" stroke="var(--foreground)" strokeWidth="2.5" strokeLinecap="round" pathLength={1} strokeDasharray="1 1" style={{ strokeDashoffset: flown }} />
        {STOPS.map((s, i) => {
          const [x, y] = point(s)
          return (
            <g key={i}>
              <circle cx={x} cy={y} r="7" fill="var(--background)" stroke={i <= at ? "var(--foreground)" : "var(--input)"} strokeWidth="2.5" />
            </g>
          )
        })}
        <g ref={plane}>
          <path d={PLANE} className="fill-signal stroke-background" strokeWidth="6" strokeLinejoin="round" paintOrder="stroke" transform="scale(1.2)" />
        </g>
      </svg>
      <ol aria-label="Setup steps" className="grid grid-cols-3 gap-3 text-center text-sm">
        {steps.map(([title, text], i) => (
          <li key={title} aria-current={i === at ? "step" : undefined} className="text-muted-foreground">
            <b className={cn("block font-semibold text-balance", i <= at && "text-foreground")}>
              {i < at && <CheckIcon className="mr-1 inline size-4 align-[-3px] text-foreground" aria-label="Done:" />}
              {title}
            </b>
            <span className="block text-balance max-sm:text-xs">{text}</span>
          </li>
        ))}
      </ol>
    </div>
  )
}

const JOB_STEPS = ["Added", "Rated", "Resume", "Form", "Sent"]

/** The same route, level and small, for one job. */
export function JobRoute({ at }: { at: number }) {
  const part = at / (JOB_STEPS.length - 1)
  return (
    <div className="mt-5">
      <div className="relative mx-[10%] h-5" aria-hidden="true">
        <div className="absolute inset-x-0 top-1/2 h-0.5 -translate-y-1/2 bg-border" />
        <motion.div className="absolute inset-x-0 top-1/2 -mt-px h-0.5 origin-left bg-foreground" initial={false} animate={{ scaleX: part }} />
        {JOB_STEPS.map((s, i) => (
          <span key={s} className={cn("absolute top-1/2 size-2.5 -translate-1/2 rounded-full border-2 bg-card transition-colors duration-200", i <= at ? "border-foreground" : "border-input")} style={{ left: `${i * 25}%` }} />
        ))}
        <motion.span className="absolute top-1/2 -mt-3.5 -ml-3.5 grid size-7 place-items-center bg-card text-signal" initial={false} animate={{ left: `${part * 100}%` }}>
          <Plane className="size-5" />
        </motion.span>
      </div>
      <ol aria-label="Progress" className="mt-1.5 grid grid-cols-5 text-center text-[0.8125rem] text-muted-foreground">
        {JOB_STEPS.map((s, i) => (
          <li key={s} aria-current={i === at ? "step" : undefined} className={cn(i < at && "text-foreground", i === at && "font-semibold text-signal")}>{s}</li>
        ))}
      </ol>
    </div>
  )
}
