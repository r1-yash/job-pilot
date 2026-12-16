import { fileURLToPath } from "node:url"
import tailwindcss from "@tailwindcss/vite"
import react from "@vitejs/plugin-react"
import { defineConfig } from "vite"

// The Python server sends these files by name, so the names are fixed: no hashes, one script, one stylesheet.
// __NONCE__ is replaced on every request (dashboard.py).
export default defineConfig({
  plugins: [react(), tailwindcss()],
  resolve: { alias: { "@": fileURLToPath(new URL("./src", import.meta.url)) } },
  base: "/",
  html: { cspNonce: "__NONCE__" },
  build: {
    outDir: fileURLToPath(new URL("../server/src/job_pilot/static", import.meta.url)),
    emptyOutDir: true,
    assetsDir: "",
    assetsInlineLimit: 0,
    modulePreload: false,
    chunkSizeWarningLimit: 1500,
    rollupOptions: {
      output: { entryFileNames: "app.js", chunkFileNames: "[name].js", assetFileNames: "[name][extname]", codeSplitting: false },
    },
  },
})
