import { useEffect, useRef } from "react"

/** The hover text of everything with data-tip. It shows at once and by touch: the browser's own title text waits. */
export function Tip() {
  const ref = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const t = ref.current!
    const hide = () => (t.hidden = true)
    const show = (ev: Event) => {
      const on = (ev.target as Element | null)?.closest?.<HTMLElement>("[data-tip]")
      t.hidden = !on
      if (!on) return
      t.textContent = on.dataset.tip!
      const a = on.getBoundingClientRect(), b = t.getBoundingClientRect()
      const x = Math.max(8, Math.min(innerWidth - b.width - 8, a.left + a.width / 2 - b.width / 2))
      const y = a.top - b.height - 8
      t.style.transform = `translate(${Math.round(x)}px, ${Math.round(y < 8 ? a.bottom + 8 : y)}px)`
    }
    const leave = (ev: PointerEvent) => void (ev.pointerType !== "touch" && hide()) // a lifted finger leaves too
    const root = document.documentElement
    for (const n of ["pointerover", "pointerdown", "focusin"]) document.addEventListener(n, show)
    root.addEventListener("pointerleave", leave)
    addEventListener("scroll", hide, true)
    return () => {
      for (const n of ["pointerover", "pointerdown", "focusin"]) document.removeEventListener(n, show)
      root.removeEventListener("pointerleave", leave)
      removeEventListener("scroll", hide, true)
    }
  }, [])
  return <div ref={ref} role="tooltip" hidden className="pointer-events-none fixed top-0 left-0 z-60 rounded-md bg-popover px-2.5 py-1.5 text-[0.8125rem] font-medium whitespace-nowrap text-popover-foreground shadow-soft" />
}
