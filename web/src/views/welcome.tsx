import { useRef, useState, type ReactNode } from "react"
import { cn } from "cn"
import { AnimatePresence, motion } from "motion/react"
import { BoardingPasses, type PassKey } from "@/components/boarding-passes"
import { Help } from "@/components/bits"
import { DropZone } from "@/components/drop-zone"
import { FlightPath } from "@/components/flight-path"
import { Brand } from "@/components/plane"
import { Item, Line, SetupCard, NeedsCard, WorkingCard } from "@/components/queue-cards"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { stage as stageOf, typed, yours } from "@/lib/queue"
import { act, go, useData } from "@/lib/store"

const STEPS: [string, string][] = [
  ["Add your resume", "And say what you want"],
  ["Check your details", "Claude asks, you confirm"],
  ["Approve your resume", "Then find jobs"],
]
const EMPTY = { roles: "", places: "", years: "" }

/** The first visit: a form, then the setup conversation. There is no sidebar until setup is done. */
export function Welcome({ notice }: { notice: ReactNode }) {
  const state = useData((s) => s)
  const stage = stageOf(state)
  const [file, setFile] = useState<File | null>(null)
  const [text, setText] = useState(EMPTY)
  const [focus, setFocus] = useState<PassKey | null>(null)
  const step = stage === "welcome" ? 0 : state.setup.draft ? 2 : 1
  const answers = stage === "welcome"
    ? { resume: file?.name ?? "", roles: text.roles.trim(), places: text.places.trim(), years: text.years.trim() }
    : typed(state)

  return (
    <div className="min-h-dvh overflow-hidden">
      <div className="mx-auto flex min-h-dvh max-w-[1440px] flex-col px-4 sm:px-8">
        <header className="flex h-16 items-center gap-2 sm:gap-4">
          <div className="mr-auto"><Brand /></div>
          <Connected on={state.queue.worker_alive} className="max-sm:hidden" />
          <Button type="button" variant="ghost" className="text-foreground" onClick={() => go("profile")}>Look around</Button>
        </header>
        {notice}
        <main className="flex flex-1 flex-col gap-8 pt-6 pb-12 lg:grid lg:grid-cols-[minmax(0,1.02fr)_minmax(0,1fr)] lg:items-center lg:gap-12 lg:pt-4">
          <div className="mx-auto w-full max-w-[36rem] max-lg:order-1">
            <AnimatePresence mode="wait">
              {stage === "welcome" ? (
                <motion.div key="form" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, transition: { duration: 0.12 } }}>
                  <Feed />
                  <JoinForm file={file} setFile={setFile} text={text} setText={setText} setFocus={setFocus} />
                </motion.div>
              ) : (
                <motion.div key="talk" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, transition: { duration: 0.12 } }}>
                  <Talk asking={stage === "asking"} />
                </motion.div>
              )}
            </AnimatePresence>
          </div>
          <div className="contents lg:block">
            <div className="max-lg:order-3"><BoardingPasses answers={answers} focus={focus} /></div>
            <FlightPath steps={STEPS} at={step} className={cn("mx-auto w-full max-w-[34rem] lg:mt-4", stage === "welcome" ? "max-lg:order-4" : "max-lg:order-0")} />
          </div>
        </main>
      </div>
    </div>
  )
}

export function Connected({ on, className }: { on: boolean; className?: string }) {
  return (
    <p className={cn("flex items-center gap-2 text-sm", on ? "text-foreground" : "text-muted-foreground", className)}>
      <span className={cn("size-2 shrink-0 rounded-full", on ? "bg-foreground" : "border-2 border-input")} aria-hidden="true" />
      {on ? "Claude is connected" : "Claude is not connected"}
    </p>
  )
}

function Talk({ asking }: { asking: boolean }) {
  const needs = useData((s) => s.queue.entries).filter(yours)
  return (
    <>
      <AnimatePresence mode="wait" initial={false}>
        <motion.div key={String(asking)} initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, transition: { duration: 0.1 } }}>
          <h1 className="text-[clamp(1.9rem,4vw,2.75rem)] leading-[1.06] font-bold text-balance wide">{asking ? "Claude needs your answer" : "Setting up your profile"}</h1>
          <p className="mt-3 max-w-[48ch] text-base text-pretty text-muted-foreground">
            {asking ? "Check this, then carry on. Nothing goes into your profile until you confirm it." : "Keep this page and Claude Code open. Questions for you appear here."}
          </p>
        </motion.div>
      </AnimatePresence>
      <ul className="mt-6 grid gap-3 empty:hidden">
        <AnimatePresence mode="popLayout" initial={false}>
          {needs.map((e) => <Item key={e.id}>{e.kind === "setup" ? <SetupCard e={e} /> : <NeedsCard e={e} />}</Item>)}
        </AnimatePresence>
      </ul>
      <Feed className="mt-6" />
    </>
  )
}

/** What else is in the queue: the setup that is running or waits, or why the last one failed. */
function Feed({ className = "mb-6" }: { className?: string }) {
  const entries = useData((s) => s.queue.entries).filter((e) => !yours(e))
  if (!entries.length) return null
  return (
    <ul className={cn("grid gap-3", className)}>
      {entries.map((e) => (
        <li key={e.id}>{["working", "submitting"].includes(e.state) ? <WorkingCard e={e} /> : <div className="rounded-xl border bg-card shadow-soft"><Line e={e} /></div>}</li>
      ))}
    </ul>
  )
}

const read = (file: File) =>
  new Promise<string>((ok, no) => {
    const r = new FileReader()
    r.onload = () => ok(String(r.result))
    r.onerror = () => no(r.error)
    r.readAsDataURL(file)
  })
const wrongFile = (f: File) =>
  !/\.(pdf|docx|tex)$/i.test(f.name) ? "Choose a PDF, Word (.docx) or LaTeX (.tex) file." : f.size > 8 * 1024 * 1024 ? "That file is too big. The limit is 8 MB." : ""

function JoinForm({ file, setFile, text, setText, setFocus }: {
  file: File | null
  setFile: (f: File | null) => void
  text: typeof EMPTY
  setText: (t: typeof EMPTY) => void
  setFocus: (k: PassKey | null) => void
}) {
  const [errors, setErrors] = useState<Partial<Record<PassKey | "form", string>>>({})
  const [busy, setBusy] = useState(false)
  const inputs = useRef<Partial<Record<PassKey, HTMLInputElement | null>>>({})
  const bad = (message: string, at: PassKey | "form" = "form") => {
    setErrors({ [at]: message })
    if (at !== "form" && message) inputs.current[at]?.focus()
  }

  async function send() {
    if (!file) return bad("Choose your resume first.", "resume")
    if (wrongFile(file)) return bad(wrongFile(file), "resume")
    for (const [k, m] of [["roles", "Type at least one role."], ["places", "Type a place, or Remote."], ["years", "Type a number."]] as const) if (!text[k].trim()) return bad(m, k)
    const years = Number(text.years)
    if (!(years >= 0 && years <= 60)) return bad("Type a number, such as 3.", "years")
    setErrors({})
    setBusy(true)
    try {
      const url = await read(file)
      await act("setup", { name: file.name, file: url.slice(url.indexOf(",") + 1), ...text }, (m) => setErrors(m ? { form: m } : {}))
    } catch {
      bad("That file could not be read. Try again.", "resume")
    } finally {
      setBusy(false)
    }
  }

  const field = (k: "roles" | "places" | "years", label: string, hint: string) => (
    <>
      <label htmlFor={"w-" + k} className="mb-1.5 block text-sm font-semibold">{label}</label>
      <Input
        id={"w-" + k}
        name={k}
        ref={(n) => void (inputs.current[k] = n)}
        className="h-12 rounded-lg bg-card text-base md:text-base"
        type="text"
        autoComplete="off"
        inputMode={k === "years" ? "decimal" : "text"}
        placeholder={hint}
        value={text[k]}
        aria-invalid={!!errors[k]}
        aria-describedby={`w-${k}-h`}
        onChange={(e) => {
          setText({ ...text, [k]: e.target.value })
          if (errors[k]) setErrors({})
        }}
        onFocus={() => setFocus(k)}
        onBlur={() => setFocus(null)}
      />
      <Help id={`w-${k}-h`} bad>{errors[k]}</Help>
    </>
  )

  return (
    <>
      <h1 className="text-[clamp(2.6rem,5.6vw,4.25rem)] leading-[0.98] font-extrabold text-balance wide">
        Land your <span className="whitespace-nowrap">next job</span>
      </h1>
      <p className="mt-4 max-w-[46ch] text-[1.0625rem] text-pretty text-muted-foreground">
        Start with your resume. Claude reads it, checks the details with you, then looks for jobs that fit.
      </p>
      <div className="mt-7 rounded-xl border bg-card p-5 shadow-soft sm:p-6">
        <form
          noValidate
          className="grid grid-cols-[minmax(0,1fr)] gap-5 sm:grid-cols-[minmax(0,1fr)_14rem] sm:gap-x-4"
          onSubmit={(ev) => {
            ev.preventDefault()
            send()
          }}
        >
          <div className="sm:col-span-2">
            <label htmlFor="w-resume" className="mb-1.5 block text-sm font-semibold">Your resume</label>
            <DropZone
              id="w-resume"
              file={file}
              error={errors.resume ?? ""}
              inputRef={(n) => void (inputs.current.resume = n)}
              onFile={(f) => {
                setFile(f)
                setErrors(f && wrongFile(f) ? { resume: wrongFile(f) } : {})
              }}
              onFocus={() => setFocus("resume")}
              onBlur={() => setFocus(null)}
            />
            <Help id="w-resume-h" bad>{errors.resume}</Help>
          </div>
          <div className="sm:col-span-2">{field("roles", "Roles you want", "Backend engineer, data engineer")}</div>
          <div>{field("places", "Where", "Remote, or Example City")}</div>
          <div>{field("years", "Years of full-time experience", "0 if just starting")}</div>
          <div className="sm:col-span-2">
            <Button type="submit" variant="start" disabled={busy} className="h-12 w-full text-[1.0625rem]">{busy ? "Sending…" : "Set up my profile"}</Button>
            <Help bad>{errors.form}</Help>
          </div>
        </form>
      </div>
      <p className="mt-4 px-1 text-sm text-pretty text-muted-foreground">
        Your resume file stays in your job-pilot folder on this computer. Claude reads it to set you up. Nothing is sent to an employer without your say.
      </p>
    </>
  )
}

