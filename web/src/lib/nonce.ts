import { setNonce } from "get-nonce"

// The CSP allows only <style> elements that carry this page's nonce. Radix adds one while a sheet is open.
export const nonce = document.querySelector<HTMLScriptElement>("script[nonce]")?.nonce
if (nonce) setNonce(nonce)
