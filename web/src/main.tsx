import { nonce } from "@/lib/nonce"
import "./index.css"
import { createRoot } from "react-dom/client"
import { App } from "@/app"
import { poll } from "@/lib/store"

createRoot(document.getElementById("root")!).render(<App nonce={nonce} />)
poll()
