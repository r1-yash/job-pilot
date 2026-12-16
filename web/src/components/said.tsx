import { useState } from "react"
import { cn } from "cn"
import { motion } from "motion/react"
import { ease } from "@/lib/motion"

const heard = new Set<string>()

/**
 * Claude's message as a readable sheet. Every line stays word for word, as text: only its look depends on its shape.
 * A new message fades in, once.
 */
export function Said({ text }: { text: string }) {
  const [fresh] = useState(() => !heard.has(text) && !!heard.add(text))
  const lines = text.split("\n").map((l) => l.trim())
  return (
    <div tabIndex={0} role="group" aria-label="Message from Claude" className="max-h-[46dvh] overflow-y-auto rounded-sm [overflow-wrap:anywhere]">
      {lines.map((l, i) => {
        if (!l) return <div key={i} className="h-3" />
        const pair = l.match(/^([\p{L}][\p{L} ()/]{0,22}:)\s+(\S.*)$/u)
        const dot = /^[-•*] /.test(l)
        const head = !dot && !pair && lines[i + 1] && l.length < 40 && (i === 0 || !lines[i - 1]) && !/[.,;!?]$/.test(l)
        return (
          <motion.p
            key={i}
            initial={fresh ? { opacity: 0, y: 4 } : false}
            animate={{ opacity: 1, y: 0 }}
            transition={{ duration: 0.2, ease }}
            className={cn("mt-0.5", dot && "pl-[1em] -indent-[1em] text-muted-foreground", pair && "grid grid-cols-[5.5rem_minmax(0,1fr)] gap-3 sm:grid-cols-[8rem_minmax(0,1fr)]", head && "font-semibold wide")}
          >
            {pair ? (
              <>
                <span className="text-muted-foreground">{pair[1]} </span>
                <span>{pair[2]}</span>
              </>
            ) : (
              l
            )}
          </motion.p>
        )
      })}
    </div>
  )
}
