import { useSyncExternalStore } from "react"
import { MotionGlobalConfig } from "motion/react"

// "Reduce motion" turns everything off: Motion jumps to the end, index.css stops CSS animations.
const query = matchMedia("(prefers-reduced-motion: reduce)")
const apply = () => void (MotionGlobalConfig.skipAnimations = query.matches)
apply()
query.addEventListener("change", apply)
export const useStill = () =>
  useSyncExternalStore((f) => (query.addEventListener("change", f), () => query.removeEventListener("change", f)), () => query.matches)

export const ease = [0.22, 1, 0.36, 1] as const
