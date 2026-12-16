import { MotionConfig } from "motion/react"
import { Empty } from "@/components/bits"
import { Notice, Shell, useTitle } from "@/components/shell"
import { Tip } from "@/components/tip"
import { ease } from "@/lib/motion"
import { firstVisit } from "@/lib/queue"
import { useStore } from "@/lib/store"
import { Applications } from "@/views/applications"
import { Home } from "@/views/home"
import { JobSheet } from "@/views/job-sheet"
import { Jobs } from "@/views/jobs"
import { Profile } from "@/views/profile"
import { Usage } from "@/views/usage"
import { Welcome } from "@/views/welcome"

const PAGES = { home: Home, jobs: Jobs, applications: Applications, profile: Profile, usage: Usage }

export function App({ nonce }: { nonce?: string }) {
  return (
    <MotionConfig nonce={nonce} transition={{ duration: 0.2, ease }}>
      <Page />
      <Tip />
    </MotionConfig>
  )
}

function Page() {
  useTitle()
  const ready = useStore((s) => !!s.data)
  const first = useStore((s) => !!s.data && s.view.at === "home" && firstVisit(s.data))
  const at = useStore((s) => s.view.at)
  const problem = useStore((s) => s.problem)
  if (!ready)
    return (
      <main className="mx-auto max-w-3xl p-6">
        {problem ? (
          <>
            <Notice className="mb-5" />
            <Empty title="Can’t read your jobs">See the message at the top of the page.</Empty>
          </>
        ) : (
          <p className="text-muted-foreground">Reading your jobs…</p>
        )}
      </main>
    )
  if (first) return <Welcome notice={<Notice />} />
  const View = PAGES[at]
  return (
    <>
      <Shell><View /></Shell>
      <JobSheet />
    </>
  )
}
