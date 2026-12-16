#!/bin/sh
# Starts the pilotfish browser. It refuses to start while its upload folder is missing, so make the folder
# first: then no restart is needed after the first setup. Same fallbacks as paths.py and hooks/permission.sh.
# Nothing here may write to stdout, which carries the MCP protocol.
dir=${PILOTFISH_UPLOAD_DIR:-}
case $dir in
  '' | /upload | *'${'*) dir=$HOME/job-pilot/upload ;;
  '~/'*) dir=$HOME/${dir#??} ;;
  '$HOME/'*) dir=$HOME/${dir#??????} ;;
esac
mkdir -p "$dir" >&2
export PILOTFISH_UPLOAD_DIR="$dir"
exec npx -y '@gaiventures/pilotfish-mcp@^0.1.142'
