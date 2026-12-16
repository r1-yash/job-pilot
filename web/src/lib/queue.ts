import type { Action, Entry, State } from "@/lib/types"

export const TASK: Record<string, [string, string]> = {
  setup: ["Set up your profile", "Reading your resume"],
  find: ["Find new jobs", "Searching the boards you follow"],
  triage: ["Rate new jobs", "Comparing them with your profile"],
  run: ["Apply to the best matches", "Choosing which jobs to apply to"],
  ask: ["Your request", ""],
}
export const yours = (e: Entry) => e.orphaned || ["needs_you", "filled"].includes(e.state)
export const mine = (s: State) => s.queue.entries.filter(yours)

/** An entry's title, and the line below it. */
export function names(e: Entry): [string, string] {
  if (e.kind === "ask") return [e.text, TASK.ask[0]]
  if (e.kind === "run") return [`Apply to the best ${e.count}`, ""]
  if (e.kind !== "job") return [TASK[e.kind][0], ""]
  let host = e.url
  try {
    host = new URL(e.url).hostname
  } catch {}
  return [e.title || host, e.company || "Not read yet"]
}

export function says(e: Entry) {
  if (e.actions.includes("not_sent")) return "Claude had reached the submit button. Check your email or the form: was this application sent?"
  if (e.actions.includes("refill")) return "This form was filled in, but the browser it was in has closed."
  if (e.state === "filled") return "The form is filled in and open in the browser window. Check it and submit, then confirm here."
  return e.orphaned ? "The Claude session working on this was closed." : ""
}

/** The main buttons of an entry: what each says, and what it sends. */
export function choices(e: Entry) {
  const all: Partial<Record<Action, [string, string, object]>> = {
    sent: [e.actions.includes("not_sent") ? "Yes, it was sent" : "I submitted it", "sent", { sent: true }],
    not_sent: ["No, try again", "sent", { sent: false }],
    refill: ["Fill it again", "sent", { sent: false }],
    retry: [e.state === "needs_you" ? "Done, carry on" : "Try again", "retry", {}],
    prepare_anyway: ["Apply anyway", "retry", { prepare_anyway: true }],
  }
  return e.actions.flatMap((a) => (all[a] ? [{ text: all[a][0], path: all[a][1], body: { id: e.id, ...all[a][2] } }] : []))
}

// ---------------------------------------------------------------- the first visit
export const firstVisit = (s: State) => s.setup.needed && !s.jobs.length && !s.applications.length
export type Stage = "welcome" | "working" | "asking"
export function stage(s: State): Stage {
  const setup = s.queue.entries.filter((e) => e.kind === "setup")
  if (!setup.some((e) => !["done", "failed"].includes(e.state))) return "welcome"
  return setup.some(yours) ? "asking" : "working"
}
/** What the user typed on the welcome form, read back from the setup task it became (dashboard.py do_setup). */
export function typed(s: State) {
  const text = s.queue.entries.findLast((e) => e.kind === "setup")?.text ?? ""
  const line = (name: string) => text.split("\n").find((l) => l.startsWith(name + ": "))?.slice(name.length + 2).trim() ?? ""
  return {
    resume: line("Resume").split(/[\\/]/).pop() ?? "",
    roles: line("Roles I want"),
    places: line("Where"),
    years: line("Years of full-time experience"),
  }
}
