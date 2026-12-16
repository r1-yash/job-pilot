import type { State } from "@/lib/types"

const hash = new URLSearchParams(location.hash.slice(1))
if (hash.get("token")) {
  sessionStorage.setItem("token", hash.get("token")!)
  history.replaceState(null, "", location.pathname + location.search) // keep it out of the address bar
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

export async function call<T = unknown>(path: string, body?: object): Promise<T> {
  const r = await fetch("/api/" + path, {
    method: body ? "POST" : "GET",
    cache: "no-store",
    headers: { "X-Token": sessionStorage.getItem("token") || "", ...(body && { "Content-Type": "application/json" }) },
    body: body && JSON.stringify(body),
  })
  const data = await r.json().catch(() => ({}))
  if (!r.ok) throw new ApiError(data.error || "That didn’t work. Try again.", r.status)
  return data
}

/** The new state, with every part that didn't change kept as the same object, so a poll redraws only what is new. */
export function keep(old: State | null, next: State): State {
  if (!old) return next
  let same = true
  const out = { ...next } as Record<string, unknown>
  for (const k of Object.keys(next) as (keyof State)[]) {
    if (JSON.stringify(old[k]) === JSON.stringify(next[k])) out[k] = old[k]
    else same = false
  }
  return same ? old : (out as unknown as State)
}
