#!/bin/sh
# Tells the dashboard when Claude Code is waiting for the user's permission in the terminal.
#   claim  after queue_next: remember this session as the one working the queue
#   ask    a permission prompt is about to appear: write permission.json, if it is that session
#   clear  a tool ran, or the turn moved on: remove permission.json, if it is that session's
# It only observes. It prints nothing and always exits 0, so it can't allow, deny or block anything.
# `clear` runs after every tool call in every session, so it stops at once when there is nothing to clear.

home=${CLAUDE_PLUGIN_OPTION_JOB_PILOT_HOME:-}
case $home in
  '' | *'${'*) home=$HOME/job-pilot ;;
  '~') home=$HOME ;;
  '~/'*) home=$HOME/${home#??} ;;
  '$HOME/'*) home=$HOME/${home#??????} ;;
esac

case $1 in
  claim) [ -d "$home" ] || exit 0 ;;
  ask) [ -f "$home/queue.session" ] || exit 0 ;;
  clear) [ -f "$home/permission.json" ] || exit 0 ;;
  *) exit 0 ;;
esac

# Only the session ID and the tool's name are kept. Its input can hold form answers.
node -e '
const fs = require("fs"), [mode, home] = process.argv.slice(1);
const session = home + "/queue.session", note = home + "/permission.json";
const write = (path, text) => { fs.writeFileSync(path + ".tmp", text); fs.renameSync(path + ".tmp", path); };
try {
  const d = JSON.parse(fs.readFileSync(0, "utf8")), id = String(d.session_id || "");
  if (!id) process.exit(0);
  if (mode === "claim") {
    if (!/(^|[^A-Za-z])ERROR:/.test(JSON.stringify(d.tool_response || ""))) write(session, id);
  } else if (mode === "ask") {
    if (fs.readFileSync(session, "utf8") === id)
      write(note, JSON.stringify({ session_id: id, tool: String(d.tool_name || ""), at: new Date().toISOString() }));
  } else if (JSON.parse(fs.readFileSync(note, "utf8")).session_id === id) fs.unlinkSync(note);
} catch {}
' "$1" "$home" >/dev/null 2>&1
exit 0
