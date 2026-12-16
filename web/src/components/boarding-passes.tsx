import { cn } from "cn"
import { BriefcaseIcon, FileTextIcon, GaugeIcon, MapPinIcon } from "lucide-react"
import { motion } from "motion/react"

export type PassKey = "resume" | "roles" | "places" | "years"
export type Passes = Record<PassKey, string>

// From the back of the rack to the front.
const PASSES = [
  { key: "years", label: "Experience", Icon: GaugeIcon },
  { key: "places", label: "Where", Icon: MapPinIcon },
  { key: "roles", label: "Roles", Icon: BriefcaseIcon },
  { key: "resume", label: "Resume", Icon: FileTextIcon },
] as const
const W = 336, H = 190, GAP = 98, DEPTH = GAP * 3 + 96
const LEAN = 29 // degrees. H * sin(LEAN) stays under GAP, so a leaning pass never cuts through the standing one behind it
const TEAR = W * 0.76

// A card with a round notch at each end of its tear line.
const SHAPE = `M14 1H${TEAR - 11}a11 11 0 0 0 22 0H${W - 14}a13 13 0 0 1 13 13V${H - 14}a13 13 0 0 1-13 13H${TEAR + 11}a11 11 0 0 0-22 0H14a13 13 0 0 1-13-13V14A13 13 0 0 1 14 1Z`

function shown(key: PassKey, value: string) {
  if (key !== "years" || isNaN(+value)) return value
  return +value === 0 ? "Just starting" : `${value} year${+value === 1 ? "" : "s"}`
}

/** A rack of four boarding passes, one per answer on the welcome form. A pass stands up once its answer is there, and lifts while it is typed. */
export function BoardingPasses({ answers, focus }: { answers: Passes; focus: PassKey | null }) {
  return (
    <div className="grid h-[290px] place-items-center sm:h-[450px]" aria-hidden="true">
      <div className="scale-[.6] perspective-[1500px] sm:scale-[.92] xl:scale-100">
        <div className="relative transform-3d" style={{ width: W, height: H, transform: "translateY(34px) rotateX(-30deg) rotateY(-31deg)" }}>
          {/* the rack's base, flat on the ground */}
          <div className="absolute -inset-x-9 rounded-2xl border bg-card" style={{ height: DEPTH, top: H - DEPTH / 2 + 1, transform: "rotateX(90deg)" }}>
            {PASSES.map((p, i) => <div key={p.key} className="absolute inset-x-7 h-1 rounded-full bg-border" style={{ top: DEPTH / 2 + (i - 1.5) * GAP - 2 }} />)}
          </div>
          {PASSES.map((p, i) => {
            const on = !!answers[p.key]
            const lifted = focus === p.key
            return (
              <motion.div
                key={p.key}
                className="absolute inset-0 origin-bottom transform-3d"
                style={{ z: (i - 1.5) * GAP }}
                initial={false}
                animate={{ rotateX: on || lifted ? 0 : LEAN, y: lifted ? -20 : 0 }}
                transition={{ duration: 0.22, ease: "easeOut" }}
              >
                <Pass label={p.label} value={shown(p.key, answers[p.key])} Icon={p.Icon} front={i === 3} on={on} lifted={lifted} />
              </motion.div>
            )
          })}
        </div>
      </div>
    </div>
  )
}

function Pass({ label, value, Icon, front, on, lifted }: { front: boolean; label: string; value: string; Icon: typeof GaugeIcon; on: boolean; lifted: boolean }) {
  return (
    <div className={cn("relative size-full transition-colors duration-200", on ? "text-background" : "text-muted-foreground")}>
      <svg viewBox={`0 0 ${W} ${H}`} className="absolute inset-0 size-full overflow-visible">
        <path d={SHAPE} strokeWidth="2" className={cn("transition-[fill,stroke] duration-200", on ? "fill-foreground stroke-background" : lifted ? "fill-card stroke-foreground" : "fill-card stroke-input")} />
        <path d={`M${TEAR} 20V${H - 20}`} stroke="currentColor" strokeOpacity=".45" strokeWidth="2" strokeDasharray="5 6" />
      </svg>
      <div className="relative flex h-full">
        <div className="flex w-[76%] flex-col px-5 pt-3 pb-4">
          <span className="text-[12.5px] leading-none font-medium">{label}</span>
          {on ? <b className={cn("mt-1 text-[20px] leading-[1.15] font-bold wide", front ? "line-clamp-2 [overflow-wrap:anywhere]" : "truncate")}>{value.replace(/[_-]/g, "$&​")}</b> : <span className="mt-2.5 h-2.5 w-2/3 rounded-sm bg-border" />}
          <div className="mt-auto flex h-7 items-stretch gap-[3px] opacity-70">
            {[3, 1, 2, 5, 1, 3, 1, 1, 4, 2, 1, 3, 2, 1, 5, 1, 2, 3, 1, 4].map((w, i) => <i key={i} className="bg-current" style={{ width: w }} />)}
          </div>
        </div>
        <div className="grid flex-1 place-items-center"><Icon className="size-8" strokeWidth={1.75} /></div>
      </div>
    </div>
  )
}
