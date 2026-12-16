export const fmt = (n: number) => Number(n || 0).toLocaleString("en")
export const compact = (n: number) => Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(n || 0)
export const plural = (n: number, one: string) => `${fmt(n)} ${one}${n === 1 ? "" : "s"}`
export function day(d: string) {
  const x = new Date(d + "T12:00")
  if (isNaN(+x)) return d
  const year = x.getFullYear() === new Date().getFullYear() ? undefined : "numeric"
  return x.toLocaleDateString("en-GB", { day: "numeric", month: "short", year })
}
export function clock(t: string) {
  const d = new Date(t)
  return isNaN(+d) ? "" : d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" })
}
export function words(s: string) {
  s = String(s).replace(/_/g, " ")
  return s && s[0].toUpperCase() + s.slice(1)
}
/** Only web links are ever followed: the text comes from job boards. */
export function safeUrl(u: string) {
  try {
    const p = new URL(u)
    return p.protocol === "https:" || p.protocol === "http:" ? p.href : null
  } catch {
    return null
  }
}
