import type { Entry, Job } from "@/lib/types"

export const STATUS: Record<string, string> = {
  found: "Not rated", triaged: "Rated", prepared: "Resume ready", filled: "Form filled", submitted: "Applied",
  skipped: "Skipped", replied: "Replied", rejected: "Rejected", interview: "Interview", offer: "Offer",
}
export const APPLIED = ["submitted", "replied", "interview", "rejected", "offer"]
const ahead = (j: Job) => !APPLIED.includes(j.status) && j.status !== "skipped"
export const SHOW: Record<string, [string, (j: Job) => boolean]> = {
  open: ["Open", ahead],
  good: ["Good matches", (j) => j.verdict === "apply" && ahead(j)],
  stretch: ["Stretch", (j) => j.verdict === "stretch" && ahead(j)],
  new: ["Not rated", (j) => j.status === "found"],
  skipped: ["Skipped", (j) => j.status === "skipped"],
  all: ["All", () => true],
}
export const shown = (key: string) => (key in SHOW ? key : "open")
export type Tone = "strong" | "plain"
export const RATING: Record<string, [string, Tone]> = { apply: ["Good match", "strong"], stretch: ["Stretch", "plain"], skip: ["Skip", "plain"] }
export const PROGRESS: Record<string, Tone> = { filled: "strong", replied: "strong", interview: "strong", offer: "strong" }
export const queued = (entries: Entry[], id: string) =>
  entries.some((e) => e.job_id === id && !["submitted", "failed", "done"].includes(e.state))
