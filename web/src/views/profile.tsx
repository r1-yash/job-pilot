import { AnimatePresence, motion } from "motion/react"
import { Empty, PageTitle } from "@/components/bits"
import { AnswerForm } from "@/components/forms"
import { useData } from "@/lib/store"

export function Profile() {
  const questions = useData((s) => s.questions)
  if (!questions.length)
    return (
      <>
        <PageTitle>Profile</PageTitle>
        <Empty title="Nothing to answer">When a form asks something your profile doesn’t say, the question shows up here.</Empty>
      </>
    )
  return (
    <>
      <PageTitle lead="Forms often ask these. Answer them now and those applications won’t stop to ask you. Leave any you would rather decide per job.">Profile</PageTitle>
      <ul className="max-w-4xl divide-y rounded-xl border bg-card px-5 shadow-soft">
        <AnimatePresence initial={false}>
          {questions.map((q) => (
            <motion.li key={q.key} exit={{ opacity: 0, height: 0, overflow: "hidden" }}>
              <AnswerForm name={q.key} label={q.label} kind={q.kind} wide />
            </motion.li>
          ))}
        </AnimatePresence>
      </ul>
    </>
  )
}
