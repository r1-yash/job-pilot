import { useId, useRef, useState } from "react"
import { Help } from "@/components/bits"
import { Button } from "@/components/ui/button"
import { Input } from "@/components/ui/input"
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select"
import { act } from "@/lib/store"
import type { Question } from "@/lib/types"

/** One question and its answer. `entry` is the queue entry that waits for it, if one does. */
export function AnswerForm({ name, label, kind = "text", entry, wide }: { name: string; label: string; kind?: Question["kind"]; entry?: string; wide?: boolean }) {
  const id = useId()
  const [help, setHelp] = useState("")
  const [busy, setBusy] = useState(false)
  const input = useRef<HTMLInputElement & HTMLSelectElement>(null)
  const bad = (m: string) => {
    setHelp(m)
    if (m) input.current?.focus()
  }
  const props = { id, ref: input, name, "aria-describedby": id + "-h", "aria-invalid": !!help, onChange: () => help && setHelp("") }
  return (
    <form
      noValidate
      className={wide ? "grid gap-x-6 gap-y-2 py-4 sm:grid-cols-2 sm:items-center" : "mt-4"}
      onSubmit={async (ev) => {
        ev.preventDefault()
        const value = input.current!.value
        if (!value.trim()) return bad("Type an answer first.")
        setBusy(true)
        await act("answer", { key: name, value, ...(entry && { entry }) }, bad)
        setBusy(false)
      }}
    >
      <label htmlFor={id} className={wide ? "font-medium" : "mb-1.5 block text-sm font-medium"}>{label}</label>
      <div>
        <div className="flex gap-2">
          {kind === "yes_no" ? (
            <div className="flex-1 [&>div]:w-full">
              <NativeSelect {...props} defaultValue="">
                <NativeSelectOption value="">Choose</NativeSelectOption>
                <NativeSelectOption value="yes">Yes</NativeSelectOption>
                <NativeSelectOption value="no">No</NativeSelectOption>
              </NativeSelect>
            </div>
          ) : (
            <Input {...props} type="text" autoComplete="off" inputMode={kind === "number" ? "decimal" : "text"} />
          )}
          <Button type="submit" variant="outline" disabled={busy}>Save</Button>
        </div>
        <Help id={id + "-h"} bad>{help}</Help>
      </div>
    </form>
  )
}

export function ReplyForm({ id: entry, label = "Reply to Claude", className = "mt-4" }: { id: string; label?: string; className?: string }) {
  const id = useId()
  const [help, setHelp] = useState("")
  const [busy, setBusy] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  return (
    <form
      noValidate
      className={className}
      onSubmit={async (ev) => {
        ev.preventDefault()
        const i = input.current!
        if (!i.value.trim()) return i.focus()
        setBusy(true)
        if (await act("reply", { id: entry, text: i.value }, setHelp)) i.value = ""
        setBusy(false)
      }}
    >
      <label htmlFor={id} className="sr-only">{label}</label>
      <div className="flex gap-2">
        <Input id={id} ref={input} type="text" autoComplete="off" placeholder={label} aria-describedby={id + "-h"} />
        <Button type="submit" variant="outline" disabled={busy}>Send</Button>
      </div>
      <Help id={id + "-h"} bad>{help}</Help>
    </form>
  )
}
