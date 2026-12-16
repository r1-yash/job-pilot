import { useState } from "react"
import { cn } from "cn"
import { CheckIcon, FileUpIcon } from "lucide-react"
import { motion } from "motion/react"
import { ease } from "@/lib/motion"

const size = (n: number) => (n < 1048576 ? Math.max(1, Math.round(n / 1024)) + " KB" : (n / 1048576).toFixed(1) + " MB")

/**
 * The resume. The real file input lies over the box, so a click, the keyboard and a dropped file all work without help.
 */
export function DropZone({ file, error, onFile, onFocus, onBlur, inputRef, id }: {
  file: File | null
  error: string
  onFile: (f: File | null) => void
  onFocus: () => void
  onBlur: () => void
  inputRef: React.Ref<HTMLInputElement>
  id: string
}) {
  const [over, setOver] = useState(false)
  const ok = !!file && !error
  const Icon = ok ? CheckIcon : FileUpIcon
  return (
    <div
      className={cn(
        "relative flex min-h-24 items-center gap-4 rounded-lg border-[1.5px] px-5 py-4 transition-colors duration-150",
        "has-[:focus-visible]:outline-2 has-[:focus-visible]:outline-offset-2 has-[:focus-visible]:outline-ring",
        error ? "border-dashed border-destructive" : ok || over ? "border-foreground" : "border-dashed border-input hover:border-foreground",
        over ? "bg-muted" : "bg-sunk"
      )}
      onDragEnter={() => setOver(true)}
      onDragOver={() => setOver(true)}
      onDragLeave={() => setOver(false)}
      onDrop={() => setOver(false)}
    >
      <span className={cn("grid size-11 shrink-0 place-items-center rounded-md border transition-colors duration-150", ok ? "border-foreground bg-foreground text-background" : "bg-card text-foreground")}>
        <motion.span key={ok ? file.name + file.size : "none"} initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }} transition={{ duration: 0.18, ease }}><Icon className="size-5" aria-hidden="true" /></motion.span>
      </span>
      <motion.div key={file ? file.name + file.size : "none"} className="min-w-0" initial={{ opacity: 0, y: 4 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.18, ease }}>
        <b className={cn("block leading-snug font-semibold", file && "truncate")}>{over ? "Drop it here" : file ? file.name : "Choose your resume or drop it here"}</b>
        <span className="text-sm text-muted-foreground">{file ? `${size(file.size)}. Click to choose another` : "PDF, Word or LaTeX, up to 8 MB"}</span>
      </motion.div>
      <input
        ref={inputRef}
        id={id}
        name="resume"
        type="file"
        accept=".pdf,.docx,.tex"
        aria-describedby={id + "-h"}
        aria-invalid={!!error}
        className="absolute inset-0 size-full cursor-pointer opacity-0"
        onChange={(e) => onFile(e.target.files?.[0] ?? null)}
        onFocus={onFocus}
        onBlur={onBlur}
      />
    </div>
  )
}
