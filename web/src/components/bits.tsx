import { useState, type ComponentProps, type ReactNode } from "react"
import { cn } from "cn"
import { ChevronRightIcon } from "lucide-react"
import { Plane } from "@/components/plane"
import { Button } from "@/components/ui/button"
import { Collapsible, CollapsibleContent, CollapsibleTrigger } from "@/components/ui/collapsible"
import { safeUrl } from "@/lib/format"
import { act } from "@/lib/store"

/** A button that sends one change, and waits for the answer before it can be pressed again. */
export function ActButton({ path, body, say, onSent, disabled, ...props }: ComponentProps<typeof Button> & { path: string; body: object; say?: (m: string) => void; onSent?: () => void }) {
  const [busy, setBusy] = useState(false)
  return (
    <Button
      type="button"
      variant="outline"
      disabled={disabled || busy}
      onClick={async () => {
        setBusy(true)
        try {
          if (await act(path, body, say)) onSent?.()
        } finally {
          setBusy(false)
        }
      }}
      {...props}
    />
  )
}

/** A link to a web page, or plain text if the address isn't one. */
export function WebLink({ url, className, children }: { url: string; className?: string; children: ReactNode }) {
  const href = safeUrl(url)
  return href ? (
    <a href={href} target="_blank" rel="noopener noreferrer" className={cn("rounded-sm underline-offset-4 hover:underline", className)}>{children}</a>
  ) : (
    <span className={className}>{children}</span>
  )
}

/** The first letter of a company. Without a name: one of job-pilot's own tasks. */
export function Face({ name, className }: { name?: string; className?: string }) {
  return (
    <span aria-hidden="true" className={cn("grid size-10 shrink-0 place-items-center rounded-md border bg-muted font-bold", className)}>
      {name === undefined ? <Plane className="size-5" /> : (name.match(/[\p{L}\p{N}]/u) ?? ["?"])[0].toUpperCase()}
    </span>
  )
}

export function More({ label, className, children }: { label: string; className?: string; children: ReactNode }) {
  return (
    <Collapsible className={className}>
      <CollapsibleTrigger className="group/more inline-flex min-h-8 items-center gap-1 rounded-sm text-sm font-medium text-muted-foreground transition-colors hover:text-foreground max-md:min-h-11">
        <ChevronRightIcon className="size-4 transition-transform duration-200 group-data-[state=open]/more:rotate-90" aria-hidden="true" />
        {label}
      </CollapsibleTrigger>
      <CollapsibleContent className="overflow-hidden data-[state=closed]:animate-shut data-[state=open]:animate-open">
        <div className="px-0.5 pt-1 pb-1">{children}</div>
      </CollapsibleContent>
    </Collapsible>
  )
}

export function Empty({ title, children, action, className }: { title: string; children: ReactNode; action?: ReactNode; className?: string }) {
  return (
    <div className={cn("relative overflow-hidden rounded-xl border border-dashed border-input bg-card px-6 py-9", className)}>
      <svg viewBox="0 0 300 110" className="absolute right-4 bottom-2 h-28 max-sm:hidden" aria-hidden="true">
        <path d="M10 100Q170 100 252 34" fill="none" stroke="var(--input)" strokeOpacity=".6" strokeWidth="2" strokeDasharray="1 8" strokeLinecap="round" />
        <g transform="translate(262 25) rotate(-39) scale(1.1)" className="text-muted-foreground"><path d="M15 0L-1-3.2-8-13H-11.5L-7.5-2.6-12.5-2-15.5-6.5H-18L-16.4 0-18 6.5H-15.5L-12.5 2-7.5 2.6-11.5 13H-8L-1 3.2Z" fill="currentColor" /></g>
      </svg>
      <h2 className="relative text-lg font-semibold wide">{title}</h2>
      <p className="relative mt-1 max-w-[52ch] text-muted-foreground">{children}</p>
      {action && <div className="relative mt-4">{action}</div>}
    </div>
  )
}

export const PageTitle = ({ children, lead }: { children: ReactNode; lead?: ReactNode }) => (
  <header className="mb-6">
    <h1 className="text-[1.875rem] leading-tight font-bold wide">{children}</h1>
    {lead && <p className="mt-1.5 max-w-[70ch] text-pretty text-muted-foreground">{lead}</p>}
  </header>
)

export function GroupTitle({ children, count }: { children: ReactNode; count?: number }) {
  return (
    <h2 className="mb-3 flex items-baseline gap-2 text-[1.0625rem] font-semibold wide">
      {children}
      {count !== undefined && <span className="text-sm font-medium text-muted-foreground">{count}</span>}
    </h2>
  )
}

export const Help = ({ id, bad, children }: { id?: string; bad?: boolean; children?: ReactNode }) => (
  <p id={id} aria-live="polite" className={cn("text-sm", children ? "mt-1.5" : "hidden", bad ? "text-destructive" : "text-muted-foreground")}>{children}</p>
)
