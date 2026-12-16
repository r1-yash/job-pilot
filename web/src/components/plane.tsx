import { cn } from "cn"

/** The plane, seen from above and flying to the right, around 0,0. */
export const PLANE = "M15 0L-1-3.2-8-13H-11.5L-7.5-2.6-12.5-2-15.5-6.5H-18L-16.4 0-18 6.5H-15.5L-12.5 2-7.5 2.6-11.5 13H-8L-1 3.2Z"

export function Plane({ className }: { className?: string }) {
  return (
    <svg viewBox="-20 -16 38 32" className={cn("fill-current stroke-current", className)} strokeWidth="1.5" strokeLinejoin="round" aria-hidden="true">
      <path d={PLANE} />
    </svg>
  )
}

export function Brand() {
  return (
    <p className="flex shrink-0 items-center gap-2.5 whitespace-nowrap text-[1.0625rem] font-bold wide">
      <span className="grid size-8 shrink-0 place-items-center rounded-md bg-foreground text-background">
        <Plane className="size-5 -rotate-35" />
      </span>
      job-pilot
    </p>
  )
}
