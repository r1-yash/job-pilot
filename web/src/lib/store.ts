import { useSyncExternalStore } from "react"
import { ApiError, call, keep } from "@/lib/api"
import type { State } from "@/lib/types"

export const VIEWS = { home: "Home", jobs: "Jobs", applications: "Applications", profile: "Profile", usage: "Usage" } as const
export type ViewName = keyof typeof VIEWS
export interface View {
  at: ViewName
  q: string
  show: string
}
interface Store {
  data: State | null
  view: View
  /** A problem to show at the top of the page. A passing one goes away by itself. */
  problem: string
  /** The job whose sheet is open. */
  job: string | null
}

// Where you are is kept in the address, so a reload comes back to it.
const params = new URLSearchParams(location.search)
const at = params.get("at") ?? ""
let store: Store = {
  data: null,
  view: { at: at in VIEWS ? (at as ViewName) : "home", q: params.get("q") ?? "", show: params.get("show") || "open" },
  problem: "",
  job: null,
}
const listeners = new Set<() => void>()
function set(next: Partial<Store>) {
  if ((Object.keys(next) as (keyof Store)[]).every((k) => store[k] === next[k])) return
  store = { ...store, ...next }
  for (const f of listeners) f()
}
const subscribe = (f: () => void) => (listeners.add(f), () => listeners.delete(f))

export const useStore = <T,>(pick: (s: Store) => T) => useSyncExternalStore(subscribe, () => pick(store))
/** The server's state. Only drawn once there is one. */
export const useData = <T,>(pick: (s: State) => T) => useStore((s) => pick(s.data!))

export function setView(more: Partial<View>) {
  const view = { ...store.view, ...more }
  const p = new URLSearchParams()
  for (const [k, v] of Object.entries(view)) if (v) p.set(k, v)
  history.replaceState(null, "", "?" + p)
  set({ view })
}
export function go(to: ViewName, more: Partial<View> = {}) {
  setView({ at: to, ...more })
  scrollTo(0, 0)
}
export const openJob = (job: string | null) => set({ job })

let passing = 0
export function notice(text: string, pass = false) {
  clearTimeout(passing)
  set({ problem: text })
  if (pass && store.data) passing = window.setTimeout(() => set({ problem: "" }), 7000)
}

let lost = false
export async function refresh() {
  try {
    const next = await call<State>("state")
    if (lost) {
      lost = false
      set({ problem: "" })
    }
    set({ data: keep(store.data, next) })
  } catch (e) {
    lost = true
    const status = e instanceof ApiError ? e.status : 0
    notice(
      status === 403
        ? "This link has expired. Run /job-pilot:job-search again for a new one."
        : status
          ? (e as Error).message
          : "Claude Code has closed, so this page stopped updating. Your data is safe. Run /job-pilot:job-search to reopen it."
    )
  }
}

/** Send a change, then read the new state. Errors go to `say` if there is one, else to the top of the page. */
export async function act(path: string, body: object, say?: (message: string) => void): Promise<boolean> {
  try {
    await call(path, body)
    say?.("")
    await refresh()
    return true
  } catch (e) {
    if (say) say((e as Error).message)
    else notice((e as Error).message, true)
    return false
  }
}

export function poll() {
  ;(async function loop() {
    if (!document.hidden) await refresh()
    setTimeout(loop, 3000)
  })()
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden) refresh()
  })
}
