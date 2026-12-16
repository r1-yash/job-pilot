// What /api/state answers: dashboard.py state().
export type Action = "sent" | "not_sent" | "refill" | "retry" | "prepare_anyway" | "reply" | "remove"
export type Kind = "job" | "find" | "triage" | "run" | "ask" | "setup"
export interface Entry {
  id: string
  kind: Kind
  state: "queued" | "working" | "needs_you" | "parked" | "submitting" | "filled" | "submitted" | "done" | "failed"
  url: string
  job_id: string
  company: string
  title: string
  message: string
  text: string
  count: number | null
  questions: Record<string, string>
  choices: string[]
  actions: Action[]
  orphaned: boolean
  updated: string
  log: { at: string; text: string }[]
}
export interface Job {
  job_id: string
  company: string
  title: string
  location: string
  url: string
  verdict: string
  fit_score: string
  status: string
  notes: string
  found_date: string
}
export interface Application {
  job_id: string
  date: string
  company: string
  title: string
  url: string
  status: string
  note: string
  history: { date: string; status: string }[]
  resume: "" | "sent" | "current"
}
export interface Tally {
  n: number
  settled: number
  responded: number
  rejected: number
  silent: number
  waiting: number
  enough: boolean
  rate: number | null
}
export interface Tokens {
  input: number
  output: number
  cache_write: number
  cache_read: number
}
export interface Question {
  key: string
  label: string
  kind: "text" | "number" | "yes_no"
}
export interface State {
  policy: { auto_submit: boolean; auto_consent: boolean; auto_verify_code: boolean; left_today: number | null; cap: number | null }
  setup: { needed: boolean; draft: boolean }
  best: string[]
  permission: { text: string } | null
  queue: { worker_alive: boolean; entries: Entry[] }
  jobs: Job[]
  applications: Application[]
  outcomes: { total: Tally; groups: { key: string; title: string; rows: (Tally & { name: string })[] }[] }
  questions: Question[]
  tokens: {
    available: boolean
    loading?: boolean
    reason?: string
    days: (Tokens & { date: string })[]
    work: (Tokens & { name: string; title?: string; company?: string })[]
  }
}
export interface JobFiles {
  docs: { triage: string; answers: string; posting: string }
  resume: "" | "sent" | "current"
}
