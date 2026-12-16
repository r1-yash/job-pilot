import { useEffect, useState, type ReactNode } from "react"
import { cn } from "cn"
import { BriefcaseIcon, ChartColumnIcon, HouseIcon, SendIcon, SettingsIcon, TriangleAlertIcon, UserRoundIcon } from "lucide-react"
import { motion } from "motion/react"
import { Brand } from "@/components/plane"
import { Button } from "@/components/ui/button"
import { Sheet, SheetContent, SheetDescription, SheetTitle, SheetTrigger } from "@/components/ui/sheet"
import { Sidebar, SidebarContent, SidebarFooter, SidebarHeader, SidebarMenu, SidebarMenuBadge, SidebarMenuButton, SidebarMenuItem } from "@/components/ui/sidebar"
import { fmt } from "@/lib/format"
import { mine } from "@/lib/queue"
import { go, useData, useStore, VIEWS, type ViewName } from "@/lib/store"
import { Connected } from "@/views/welcome"

const ICONS = { home: HouseIcon, jobs: BriefcaseIcon, applications: SendIcon, profile: UserRoundIcon, usage: ChartColumnIcon }
const NAMES = Object.entries(VIEWS) as [ViewName, string][]

function useCounts(): Partial<Record<ViewName, number>> {
  const s = useData((s) => s)
  return { home: mine(s).length, jobs: s.jobs.length, applications: s.applications.length, profile: s.questions.length }
}

/** What Claude may do by itself. Shown only: it is changed in Claude Code, never here. */
function Facts() {
  const p = useData((s) => s.policy)
  const row = (text: string, value: ReactNode, on = false) => (
    <div className="flex items-center justify-between gap-2">
      <dt className="text-muted-foreground">{text}</dt>
      <dd className={cn("text-[0.8125rem] font-semibold", !on && "text-muted-foreground")}>{value}</dd>
    </div>
  )
  const yes = (text: string, v: boolean) => row(text, v ? "On" : "Off", v)
  return (
    <dl className="grid gap-1.5 text-sm">
      {yes("Submits for you", p.auto_submit)}
      {yes("Ticks consent boxes", p.auto_consent)}
      {yes("Reads email codes", p.auto_verify_code)}
      {p.cap != null && row("Left today", `${p.left_today} of ${p.cap}`)}
    </dl>
  )
}

export function Notice({ className }: { className?: string }) {
  const problem = useStore((s) => s.problem)
  const permission = useStore((s) => s.data?.permission?.text)
  const text = problem || permission
  return (
    <div role="status" className={cn(!text && "hidden", className)}>
      {text && (
        <motion.p key={text} initial={{ opacity: 0, y: -6 }} animate={{ opacity: 1, y: 0 }} className="flex items-start gap-3 rounded-lg border border-input bg-card px-4 py-3 font-medium shadow-soft">
          <TriangleAlertIcon className="mt-0.5 size-[18px] shrink-0" aria-hidden="true" />
          {text}
        </motion.p>
      )}
    </div>
  )
}

export function useTitle() {
  const waiting = useStore((s) => (s.data ? mine(s.data).length : 0))
  const permission = useStore((s) => !!s.data?.permission)
  useEffect(() => {
    document.title = permission ? "Terminal is waiting for you" : waiting ? `(${waiting}) job-pilot` : "job-pilot"
  }, [waiting, permission])
}

export function Shell({ children }: { children: ReactNode }) {
  const at = useStore((s) => s.view.at)
  const alive = useData((s) => s.queue.worker_alive)
  const counts = useCounts()
  const [open, setOpen] = useState(false)
  return (
    <div className="relative isolate mx-auto flex min-h-dvh max-w-[1520px] max-md:flex-col">
      <Sidebar>
        <SidebarHeader className="px-3 pt-3 pb-4"><Brand /></SidebarHeader>
        <SidebarContent aria-label="Pages">
          <SidebarMenu>
            {NAMES.map(([k, name]) => {
              const Icon = ICONS[k]
              return (
                <SidebarMenuItem key={k}>
                  <SidebarMenuButton aria-current={k === at ? "page" : undefined} onClick={() => go(k)}>
                    {k === at && <motion.span layoutId="here" className="absolute inset-0 -z-10 rounded-md border bg-card" />}
                    <Icon className={"transition-colors"} aria-hidden="true" />
                    {name}
                    {!!counts[k] && <SidebarMenuBadge className={cn(k === "home" && "bg-foreground text-background")} aria-label={k === "home" ? `${counts[k]} need you` : undefined}>{fmt(counts[k])}</SidebarMenuBadge>}
                  </SidebarMenuButton>
                </SidebarMenuItem>
              )
            })}
          </SidebarMenu>
        </SidebarContent>
        <SidebarFooter className="rounded-lg border bg-card p-4">
          <Connected on={alive} className="mb-1 font-semibold" />
          <Facts />
        </SidebarFooter>
      </Sidebar>

      <header className="flex h-16 items-center justify-between gap-3 px-4 md:hidden">
        <Brand />
        <Sheet open={open} onOpenChange={setOpen}>
          <SheetTrigger asChild>
            <Button type="button" variant="outline" aria-label={`${alive ? "Claude is connected" : "Claude is not connected"}. Show what it may do`}>
              <span className={cn("size-2 rounded-full", alive ? "bg-foreground" : "border-2 border-input")} aria-hidden="true" />
              <SettingsIcon aria-hidden="true" />
            </Button>
          </SheetTrigger>
          <SheetContent side="bottom" className="rounded-t-xl p-6 pb-10">
            <SheetTitle asChild><div><Connected on={alive} className="text-base font-semibold" /></div></SheetTitle>
            <SheetDescription>What Claude may do by itself. To change it, tell Claude in Claude Code.</SheetDescription>
            <Facts />
          </SheetContent>
        </Sheet>
      </header>

      <main className="min-w-0 flex-1 px-4 pt-2 pb-28 md:px-8 md:pt-7 md:pb-12">
        <Notice className="mb-5" />
        <motion.div key={at} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}>{children}</motion.div>
      </main>

      <nav aria-label="Pages" className="fixed inset-x-0 bottom-0 z-30 border-t bg-card pb-[env(safe-area-inset-bottom)] md:hidden">
        <ul className="grid grid-cols-5">
          {NAMES.map(([k, name]) => {
            const Icon = ICONS[k]
            return (
              <li key={k}>
                <button type="button" aria-current={k === at ? "page" : undefined} onClick={() => go(k)} className="relative flex h-16 w-full flex-col items-center justify-center gap-1 text-[0.6875rem] font-medium text-muted-foreground outline-offset-[-3px] border-t-2 border-transparent aria-[current]:border-foreground aria-[current]:font-semibold aria-[current]:text-foreground">
                  <Icon className="size-[22px]" aria-hidden="true" />
                  {name}
                  {k === "home" && !!counts.home && <span className="absolute top-2 left-1/2 ml-2 grid h-4 min-w-4 place-items-center rounded-sm bg-foreground px-1 text-[0.6875rem] font-bold text-background" aria-label={`${counts.home} need you`}>{counts.home}</span>}
                </button>
              </li>
            )
          })}
        </ul>
      </nav>
    </div>
  )
}
